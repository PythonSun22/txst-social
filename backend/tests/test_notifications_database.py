"""FR-40/41/50/51/70 integration with the normal engagement routes."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Response
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from test_moderation_database import ImageDatabaseFixture

from comments.routes import create_comment, delete_own_comment
from comments.schemas import CommentCreate
from models import Notification, Post, Profile
from notifications.routes import get_notifications, read_all_notifications, read_notification
from posts.routes import set_like
from user_social import change_user_follow


class NotificationDatabaseTests(ImageDatabaseFixture):
    def setUp(self):
        super().setUp()
        self.actors = [uuid4() for _ in range(6)]
        self.addCleanup(self.delete_actors)
        with self.sessions.begin() as db:
            for actor in self.actors:
                db.execute(text("insert into auth.users values (:id, :email, now())"),
                           {"id": actor, "email": f"u{actor.hex[:12]}@txstate.edu"})

    def delete_actors(self):
        with self.sessions.begin() as db:
            for actor in self.actors:
                db.execute(text("delete from auth.users where id=:id"), {"id": actor})

    def inbox(self, recipient=None):
        with self.sessions() as db:
            response = Response()
            result = get_notifications(response, db.get(Profile, recipient or self.owner), db)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            return result

    def comment(self, post_id, actor, parent_id=None):
        with self.sessions() as db:
            return create_comment(post_id, CommentCreate(body="Study group", parent_id=parent_id),
                                  Response(), db.get(Profile, actor), db)

    def like(self, post_id, actor, liked=True):
        with self.sessions() as db:
            set_like(db, post_id, db.get(Profile, actor), liked)

    def follow(self, actor, follow=True):
        with self.sessions() as db:
            change_user_follow(self.owner, db.get(Profile, actor), follow, Response(), db)

    def test_student_follow_is_private_idempotent_and_disappears_on_unfollow(self):
        actor, stranger = self.actors[:2]
        self.follow(actor)
        self.follow(actor)
        inbox = self.inbox()
        self.assertEqual((len(inbox.items), inbox.unread_count), (1, 1))
        alert = inbox.items[0]
        self.assertEqual((alert.kind, alert.actor_id, alert.post_id), ("follow", actor, None))
        self.assertEqual(self.inbox(stranger).items, [])

        with self.sessions() as db:
            read_notification(alert.latest_event_id, db.get(Profile, stranger), db)
        self.assertEqual(self.inbox().unread_count, 1)
        with self.sessions() as db:
            read_all_notifications(db.get(Profile, self.owner), db)
        self.assertEqual(self.inbox().unread_count, 0)

        self.follow(actor, False)
        self.assertEqual(self.inbox().items, [])
        self.follow(actor)
        self.assertEqual(self.inbox().items[0].latest_event_id, alert.latest_event_id)
        self.assertEqual(self.inbox().unread_count, 0)

        for role in ("anon", "authenticated"):
            with self.subTest(role=role), self.sessions() as db:
                db.execute(text(f"set local role {role}"))
                with self.assertRaises(ProgrammingError) as caught:
                    db.execute(text("select * from public.notifications"))
                self.assertEqual(caught.exception.orig.sqlstate, "42501")

    def test_likes_keep_first_three_individual_and_new_events_reopen_the_bundle(self):
        post_id = self.post(status="approved")
        self.like(post_id, self.owner)
        for actor in self.actors[:5]:
            self.like(post_id, actor)
        self.like(post_id, self.actors[4])
        inbox = self.inbox()
        self.assertEqual((len(inbox.items), inbox.unread_count), (4, 4))
        bundle = inbox.items[0]
        self.assertEqual((bundle.kind, bundle.actor_count, bundle.event_count), ("post_like", 2, 2))
        self.assertEqual((bundle.post_id, bundle.post_title), (post_id, "Campus post"))
        self.assertTrue(all(item.event_count == 1 for item in inbox.items[1:]))

        self.like(post_id, self.actors[5])
        with self.sessions() as db:
            read_notification(bundle.latest_event_id, db.get(Profile, self.owner), db)
            self.assertIsNotNone(db.get(Notification, bundle.latest_event_id).read_at)
        updated = self.inbox().items[0]
        self.assertEqual((updated.group_id, updated.actor_count, updated.unread), (bundle.group_id, 3, True))

        self.like(post_id, self.actors[5], False)
        updated = self.inbox().items[0]
        self.assertEqual((updated.group_id, updated.actor_count, updated.unread), (bundle.group_id, 2, False))
        with self.sessions.begin() as db:
            db.get(Post, post_id).deleted_at = datetime.now(timezone.utc)
        self.assertEqual(self.inbox().items, [])

    def test_replies_notify_post_author_and_count_commenters_once_per_bundle(self):
        post_id = self.post(status="approved")
        root = self.comment(post_id, self.owner)
        self.assertEqual(self.inbox().items, [])
        for actor in self.actors[:3]:
            self.comment(post_id, actor)
        first_reply = self.comment(post_id, self.actors[3], root.id)
        self.comment(post_id, self.actors[3], root.id)
        last_reply = self.comment(post_id, self.actors[4], first_reply.id)
        inbox = self.inbox()
        self.assertEqual(len(inbox.items), 4)
        bundle = inbox.items[0]
        self.assertEqual((bundle.kind, bundle.actor_count, bundle.event_count), ("post_comment", 2, 3))
        self.assertEqual(self.inbox(self.actors[3]).items, [])

        with self.sessions() as db:
            delete_own_comment(post_id, last_reply.id, db.get(Profile, self.actors[4]), db)
        updated = self.inbox().items[0]
        self.assertEqual((updated.group_id, updated.actor_count, updated.event_count), (bundle.group_id, 1, 2))
