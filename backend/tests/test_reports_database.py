"""FR-93/96/97/98: post reports, grouped re-screening and admin-decided appeals.

Runs on the same disposable loopback database as test_moderation_database
(MODERATION_TEST_DATABASE_URL=...moderation_test*). Provider calls are mocked.
"""
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException, Response
from sqlalchemy import select, text, update

from models import ModerationCheck, Post, PostReportCheck, Profile, Report, ReportAppeal
from moderation.client import ModerationError
from moderation.report_checks import (COOLDOWN_SECONDS, DISMISSED_NOTE, EXHAUSTED_NOTE, REMOVED_NOTE,
                                      run_report_check_once)
from moderation.worker import Settings
from reports.routes import (ALREADY_REVIEWED_NOTE, RESTORED_NOTE, appeal, decide_appeal, list_appeals,
                            my_reports, report_post, require_admin)
from reports.schemas import AppealCreate, AppealDecision, ReportCreate
from test_moderation_database import ImageDatabaseFixture
from test_moderation_worker import verdict

SETTINGS = Settings(max_attempts=2, retry_seconds=1)


class ReportDatabaseTests(ImageDatabaseFixture):
    def setUp(self):
        super().setUp()
        self.users = []
        self.reporter, self.second, self.admin = self.user(), self.user(), self.user(admin=True)

    def tearDown(self):
        super().tearDown()
        with self.sessions.begin() as db:
            for identity in self.users:
                db.execute(text("delete from auth.users where id=:id"), {"id": identity})

    def user(self, admin=False):
        identity = uuid4()
        self.users.append(identity)
        with self.sessions.begin() as db:
            db.execute(text("insert into auth.users values (:id, :email, now())"),
                       {"id": identity, "email": f"r{identity.hex[:12]}@txstate.edu"})
            db.execute(update(Profile).where(Profile.id == identity).values(is_admin=admin))
        return identity

    def report(self, post, who, reason="harassment"):
        with self.sessions() as db:
            return report_post(post, ReportCreate(reason=reason, detail="Mean"), Response(), db.get(Profile, who), db)

    def mine(self, who):
        with self.sessions() as db:
            return my_reports(Response(), db.get(Profile, who), db)

    def appeal(self, post, who, message="Please look again"):
        with self.sessions() as db:
            return appeal(post, AppealCreate(message=message), Response(), db.get(Profile, who), db)

    def decide(self, appeal_id, decision, who=None):
        with self.sessions() as db:
            return decide_appeal(appeal_id, AppealDecision(decision=decision, note="Reviewed"), Response(),
                                 db.get(Profile, who or self.admin), db)

    def recheck(self, result=None, error=None):
        target = {"side_effect": error} if error else {"return_value": result or verdict()}
        with patch("moderation.worker.moderate_content", **target) as provider:
            worked = run_report_check_once(self.sessions, SETTINGS)
        return worked, provider.call_count

    def test_only_published_posts_by_others_can_be_reported_once(self):
        published, pending = self.post(status="approved"), self.post()
        with self.assertRaises(HTTPException) as own:
            self.report(published, self.owner)
        self.assertEqual(own.exception.status_code, 409)
        with self.assertRaises(HTTPException):
            self.report(pending, self.reporter)
        self.assertEqual(self.report(published, self.reporter).status, "open")
        with self.assertRaises(HTTPException) as twice:
            self.report(published, self.reporter)
        self.assertEqual(twice.exception.detail, "You already reported this post.")
        with self.sessions() as db:
            self.assertEqual(db.get(Post, published).status, "approved")  # A report alone changes nothing.
            self.assertIsNotNone(db.get(PostReportCheck, published).requested_at)

    def test_reports_group_into_one_recheck_and_flag_removes_post(self):
        post = self.post(status="approved")
        self.report(post, self.reporter)
        self.report(post, self.second, "hate")
        self.assertEqual(self.recheck(verdict(flagged=True)), (True, 1))
        self.assertEqual(self.recheck(), (False, 0))  # Nothing left queued.
        with self.sessions() as db:
            self.assertEqual(db.get(Post, post).status, "removed")
            reports = db.scalars(select(Report).where(Report.post_id == post)).all()
            self.assertEqual({(r.status, r.resolution_note) for r in reports}, {("resolved", REMOVED_NOTE)})
            audit = db.scalar(select(ModerationCheck).where(ModerationCheck.post_id == post))
            self.assertEqual((audit.decision, audit.policy_version), ("block", "report-recheck-v1"))
        removed = self.mine(self.owner).removed_posts
        self.assertEqual((removed[0].post_id, removed[0].can_appeal), (post, True))
        self.assertFalse(self.mine(self.reporter).reports[0].can_appeal)

    def test_clean_recheck_dismisses_and_cooldown_delays_the_next_one(self):
        post = self.post(status="approved")
        self.report(post, self.reporter)
        self.recheck()
        mine = self.mine(self.reporter).reports[0]
        self.assertEqual((mine.status, mine.resolution_note, mine.checking, mine.can_appeal),
                         ("dismissed", DISMISSED_NOTE, False, True))
        self.report(post, self.second)
        self.assertEqual(self.recheck(), (False, 0))
        with self.sessions() as db:
            check = db.get(PostReportCheck, post)
            self.assertGreaterEqual(check.next_attempt_at, check.last_checked_at + timedelta(seconds=COOLDOWN_SECONDS))
            self.assertEqual(db.get(Post, post).status, "approved")

    def test_exhausted_recheck_is_not_a_violation_and_can_be_appealed(self):
        post = self.post(status="approved")
        self.report(post, self.reporter)
        for _ in range(SETTINGS.max_attempts):
            self.recheck(error=ModerationError("down", code="provider_connection"))
            with self.sessions.begin() as db:
                db.execute(update(PostReportCheck).where(PostReportCheck.post_id == post)
                           .values(next_attempt_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        self.assertEqual(self.recheck(), (False, 0))
        mine = self.mine(self.reporter).reports[0]
        self.assertEqual((mine.status, mine.resolution_note, mine.can_appeal), ("open", EXHAUSTED_NOTE, True))
        with self.sessions() as db:
            self.assertEqual(db.get(Post, post).status, "approved")
            self.assertIsNone(db.scalar(select(ModerationCheck).where(ModerationCheck.post_id == post)))

    def test_admin_restores_removed_post_and_later_reports_skip_recheck(self):
        post = self.post(status="approved")
        self.report(post, self.reporter)
        self.recheck(verdict(flagged=True))
        with self.assertRaises(HTTPException):
            self.appeal(post, self.second)  # Not the author and never reported it.
        filed = self.appeal(post, self.owner)
        with self.assertRaises(HTTPException):
            self.appeal(post, self.owner)
        decided = self.decide(filed.id, "overturn")
        self.assertEqual((decided.status, decided.post_status), ("overturned", "approved"))
        with self.sessions() as db:
            self.assertEqual(db.get(Post, post).status, "approved")
            report = db.scalar(select(Report).where(Report.post_id == post))
            self.assertEqual((report.status, report.resolution_note, report.resolved_by),
                             ("dismissed", RESTORED_NOTE, self.admin))
        later = self.report(post, self.second)
        self.assertEqual(later.status, "dismissed")
        self.assertEqual(self.mine(self.second).reports[0].resolution_note, ALREADY_REVIEWED_NOTE)
        self.assertEqual(self.recheck(), (False, 0))
        with self.assertRaises(HTTPException):
            self.decide(filed.id, "uphold")  # Already decided.

    def test_admin_removes_dismissed_post_and_answers_every_reporter_appeal(self):
        post = self.post(status="approved")
        self.report(post, self.reporter)
        self.report(post, self.second)
        self.recheck()
        first, second = self.appeal(post, self.reporter), self.appeal(post, self.second)
        with self.sessions() as db:
            queue = list_appeals(Response(), "open", db.get(Profile, self.admin), db)
        mine = [item for item in queue if item.post_id == post]
        self.assertEqual(len(mine), 2)
        self.assertEqual((len(mine[0].reports), mine[0].latest_check.decision), (2, "allow"))
        self.decide(first.id, "overturn")
        with self.sessions() as db:
            self.assertEqual((db.get(Post, post).status, db.get(Post, post).removed_by), ("removed", self.admin))
            self.assertEqual(db.get(ReportAppeal, second.id).status, "overturned")
            self.assertEqual({r.status for r in db.scalars(select(Report).where(Report.post_id == post))}, {"resolved"})

    def test_upheld_appeal_keeps_outcome_and_admins_cannot_judge_their_own(self):
        post = self.post(status="approved")
        self.report(post, self.admin)
        self.recheck()
        own = self.appeal(post, self.admin)
        with self.assertRaises(HTTPException):
            self.decide(own.id, "overturn")
        other_admin = self.user(admin=True)
        self.assertEqual(self.decide(own.id, "uphold", other_admin).post_status, "approved")
        with self.sessions() as db:
            with self.assertRaises(HTTPException) as hidden:
                require_admin(db.get(Profile, self.reporter))
        self.assertEqual(hidden.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
