"""FR-30/32/50/60/90/95: post validation, visibility and transactional writes."""
import os
import base64
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from uuid import uuid4
os.environ['DATABASE_URL']='postgresql+psycopg://test:test@localhost/test'
os.environ["IMAGE_PROCESSING_ENABLED"] = "false"
os.environ['MODERATION_ENABLED']='false'
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from auth import get_current_profile
from auth import get_authenticated_user_id
from database import get_db
from main import app
from models import Ban, ImageUpload, Post, PostLike, Profile, Space
from posts.schemas import PostCreate
from posts.routes import create_post, decode_cursor, delete_own_post, encode_cursor, list_posts, processing_state, serialize_posts, set_like

class PostTests(unittest.TestCase):
    def setUp(self):
        self.user=Profile(id=uuid4(),username='tester',email='tester@txstate.edu',email_verified_at=datetime.now(timezone.utc))
        self.space=Space(id=uuid4(),kind='campus',slug='general',name='General')
        self.post=Post(id=uuid4(),space_id=self.space.id,author_id=self.user.id,title='Test',body='Body',type='text',status='pending',created_at=datetime.now(timezone.utc),like_count=0,comment_count=0)
        self.db=Mock(); self.db.get.return_value=None; self.db.scalar.return_value=self.post
        self.db.scalars.return_value.all.return_value=[]
        self.db.execute.return_value.all.return_value=[]
        self.addCleanup(app.dependency_overrides.clear)

    def test_validation(self):
        for fields in ({'title':' '},{'body':' '},{'author_id':str(uuid4())},{'status':'approved'},{'body':'x'*20001},{'image_ids':[uuid4() for _ in range(5)]}):
            with self.subTest(fields=fields),self.assertRaises(ValidationError):
                PostCreate(submission_id=uuid4(),**{'title':'Title','body':'Body',**fields})
        uid=uuid4()
        with self.assertRaises(ValidationError): PostCreate(submission_id=uuid4(),title='T',image_ids=[uid,uid])
        self.assertIsNone(PostCreate(submission_id=uuid4(),title='T',image_ids=[uid]).body)
        self.assertEqual(len(PostCreate(submission_id=uuid4(), title='T', image_ids=[uuid4() for _ in range(4)]).image_ids), 4)

    def test_anonymous_feed_visibility_and_order(self):
        self.assertEqual(list_posts(Response(),cursor=None, space="general", limit=20,viewer=None,db=self.db).items,[])
        sql=str(self.db.scalars.call_args.args[0].compile(dialect=postgresql.dialect(),compile_kwargs={'literal_binds':True})).replace('public.', '')
        for clause in ("posts.status = 'approved'",'posts.deleted_at IS NULL',"spaces.slug = 'general'",'posts.created_at DESC, posts.id DESC'): self.assertIn(clause,sql)
        self.assertNotIn('OR posts.author_id',sql)

    def test_owner_feed_visibility(self):
        list_posts(Response(),cursor=None, space="general",     limit=20 ,viewer=self.user,db=self.db)
        sql=str(self.db.scalars.call_args.args[0].compile(dialect=postgresql.dialect(),compile_kwargs={'literal_binds':True})).replace('public.', '')
        self.assertIn(f"OR posts.author_id = '{self.user.id}'",sql)

    def test_my_posts_uses_feed_post_contract(self):
        rows=[]
        for values in ([self.post],[self.user],[self.space],[], []):
            result=Mock(); result.all.return_value=values; rows.append(result)
        self.db.scalars.side_effect=rows
        app.dependency_overrides[get_db]=lambda:self.db
        app.dependency_overrides[get_current_profile]=lambda:self.user
        with TestClient(app) as client:
            response=client.get('/posts/me')
        self.assertEqual(response.status_code,200)
        post=response.json()[0]
        self.assertEqual(post['author'],'tester')
        self.assertEqual((post['type'],post['url'],post['liked'],post['media']),('text',None,False,[]))

    def test_cursor(self):
        self.assertEqual(decode_cursor(encode_cursor(self.post)),(self.post.created_at,self.post.id))
        for value in ('bad','%%%%',''):
            with self.assertRaises(HTTPException): decode_cursor(value)

    def test_hot_and_top_cursors_and_sort_validation(self):
        self.post.hot_rank = 123.456
        self.post.like_count = 25
        for sort, expected in (("hot", 123.456), ("top", 25)):
            with self.subTest(sort=sort):
                cursor = encode_cursor(self.post, sort)
                self.assertEqual(decode_cursor(cursor, sort), (expected, self.post.id))
                for other in {"new", "hot", "top"} - {sort}:
                    with self.assertRaises(HTTPException):
                        decode_cursor(cursor, other)
        for sort, value in (("hot", "nan"), ("hot", "inf"), ("top", "-1"), ("top", "99999999999999999999")):
            cursor = base64.urlsafe_b64encode(f"{sort}|{value}|{self.post.id}".encode()).decode()
            with self.assertRaises(HTTPException):
                decode_cursor(cursor, sort)
        app.dependency_overrides[get_db] = lambda: self.db
        with TestClient(app) as client:
            self.assertEqual(client.get('/posts', params={'sort': 'invalid'}).status_code, 422)

    def test_each_sort_uses_its_rank_and_id_for_pagination(self):
        self.post.hot_rank = 123.456
        self.post.like_count = 25
        for sort, column in (("new", "created_at"), ("hot", "hot_rank"), ("top", "like_count")):
            with self.subTest(sort=sort):
                list_posts(Response(), cursor=encode_cursor(self.post, sort), space="general", limit=20,
                           viewer=None, db=self.db, sort=sort)
                sql = str(self.db.scalars.call_args.args[0].compile(dialect=postgresql.dialect(),
                    compile_kwargs={'literal_binds': True})).replace('public.', '')
                for clause in (f"posts.{column} DESC, posts.id DESC", f"posts.{column} <",
                               f"posts.{column} =", "posts.id <", "LIMIT 21", "posts.status = 'approved'"):
                    self.assertIn(clause, sql)

    def test_hot_feed_preserves_database_float_precision_for_cursor_boundaries(self):
        # This rank repeats on the next page if Postgres rounds it to 39847.5764864869.
        self.post.hot_rank = 39847.57648648689
        list_posts(Response(), cursor=None, space="general", limit=20, viewer=None, db=self.db, sort="hot")
        self.assertEqual(str(self.db.execute.call_args.args[0]), "SET LOCAL extra_float_digits = 3")
        self.assertEqual(self.db.method_calls[0][0], "execute")
        self.assertEqual(decode_cursor(encode_cursor(self.post, "hot"), "hot")[0], self.post.hot_rank)

    def test_combined_feed_requires_followed_spaces_and_can_include_general(self):
        self.db.scalars.side_effect = [Mock(all=Mock(return_value=["gaming", "business"])), Mock(all=Mock(return_value=[]))]
        response = Response()
        result = list_posts(response, cursor=None, limit=20, viewer=self.user, db=self.db,
                            spaces=["general", "gaming", "business", "gaming"], sort="top")
        self.assertEqual(result.items, [])
        permission = str(self.db.scalars.call_args_list[0].args[0].compile(dialect=postgresql.dialect(),
            compile_kwargs={'literal_binds': True}))
        self.assertIn(str(self.user.id), permission)
        self.assertIn("spaces.deleted_at IS NULL", permission)
        self.assertIn("'college', 'community'", permission)
        query = self.db.scalars.call_args_list[1].args[0]
        slugs = next(value for value in query.compile().params.values() if isinstance(value, list))
        self.assertEqual(set(slugs), {"general", "gaming", "business"})
        sql = str(query.compile(dialect=postgresql.dialect(), compile_kwargs={'literal_binds': True}))
        self.assertIn("posts.like_count DESC, public.posts.id DESC", sql)
        self.assertIn("posts.deleted_at IS NULL", sql)
        self.assertIn(f"OR public.posts.author_id = '{self.user.id}'", sql)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_combined_feed_rejects_unfollowed_spaces_and_allows_general_for_guests(self):
        with self.assertRaises(HTTPException) as error:
            list_posts(Response(), cursor=None, limit=20, viewer=self.user, db=self.db, spaces=["gaming"])
        self.assertEqual(error.exception.status_code, 403)
        with self.assertRaises(HTTPException) as error:
            list_posts(Response(), cursor=None, limit=20, viewer=None, db=self.db, spaces=["general", "gaming"])
        self.assertEqual(error.exception.status_code, 401)
        self.db.scalars.reset_mock()
        self.assertEqual(list_posts(Response(), cursor=None, limit=20, viewer=None, db=self.db, spaces=["general"]).items, [])
        self.db.scalars.assert_called_once()
        sql = str(self.db.scalars.call_args.args[0].compile(dialect=postgresql.dialect(), compile_kwargs={'literal_binds': True}))
        self.assertIn("spaces.slug IN ('general')", sql)

    def test_combined_feed_permits_main_college_without_changing_follows(self):
        self.user.home_college_id = uuid4()
        self.db.scalars.side_effect = [Mock(all=Mock(return_value=["business"])), Mock(all=Mock(return_value=[]))]
        self.assertEqual(list_posts(Response(), cursor=None, limit=20, viewer=self.user, db=self.db,
                                    spaces=["general", "business"]).items, [])
        permission = str(self.db.scalars.call_args_list[0].args[0].compile(dialect=postgresql.dialect(),
            compile_kwargs={'literal_binds': True}))
        self.assertIn(f"spaces.id = '{self.user.home_college_id}'", permission)
        self.assertIn(str(self.user.id), permission)
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()

    def test_delete_permission_in_response(self):
        # FR-34: display names are not identities; only verified authors get the control.
        for viewer, expected in ((self.user, True), (None, False),
                                 (Profile(id=uuid4(), email_verified_at=self.user.email_verified_at), False),
                                 (Profile(id=self.user.id), False)):
            with self.subTest(expected=expected, viewer=viewer):
                self.db.scalars.side_effect=[Mock(all=Mock(return_value=v)) for v in ([], [self.space], [], [])]
                self.assertEqual(serialize_posts(self.db, [self.post], viewer)[0].can_delete, expected)

    def test_processing_notice_prioritizes_rejection_and_unrecoverable_inputs(self):
        rejected = ImageUpload(processing_status="blocked")
        failed = ImageUpload(processing_status="failed", processing_error="provider_connection",
            recovery_required=True, uploaded_at=self.post.created_at)
        self.assertEqual(processing_state(self.post, [rejected, failed], False), ("image_rejected", False))
        self.assertEqual(processing_state(self.post, [failed], False), ("service_unavailable", True))
        failed.original_deleted_at = self.post.created_at
        self.assertEqual(processing_state(self.post, [failed], False), ("failed", False))
        failed.original_deleted_at = None
        failed.recovery_required = False
        failed.processing_error = "invalid_image"
        self.assertEqual(processing_state(self.post, [failed], False), ("failed", False))

    def test_soft_delete_text_and_image(self):
        # FR-34/32: retain the post and reusable media, decrement the space count once.
        for kind in ('text', 'image', 'link'):
            with self.subTest(kind=kind):
                self.db.reset_mock()
                self.post.type = kind
                self.post.deleted_at = None
                response = delete_own_post(self.post.id, self.user, self.db)
                self.assertEqual(response.status_code, 204)
                self.assertEqual(response.body, b'')
                self.assertIsNotNone(self.post.deleted_at.tzinfo)
                query = self.db.scalar.call_args.args[0].compile(dialect=postgresql.dialect(), compile_kwargs={'literal_binds': True})
                for clause in (str(self.user.id), 'posts.author_id =', 'posts.deleted_at IS NULL', 'FOR UPDATE'):
                    self.assertIn(clause, str(query))
                self.assertEqual(self.db.execute.call_count, 2)
                self.assertIn('FOR UPDATE', str(self.db.execute.call_args_list[0].args[0]))
                self.db.commit.assert_called_once()
                self.db.delete.assert_not_called()

    def test_delete_missing_other_author_or_already_deleted(self):
        self.db.scalar.return_value = None
        with self.assertRaises(HTTPException) as error:
            delete_own_post(self.post.id, self.user, self.db)
        self.assertEqual(error.exception.status_code, 404)
        self.db.execute.assert_called_once()  # Account lock; no counters are changed.
        self.db.commit.assert_not_called()

    def test_anonymous_writes(self):
        app.dependency_overrides[get_db]=lambda:self.db
        with TestClient(app) as client:
            self.assertEqual(client.delete(f'/posts/{self.post.id}').status_code,401)
            self.assertEqual(client.post('/posts',json={'title':'T','body':'B','submission_id':str(uuid4())}).status_code,401)
            for method in ('put','delete'): self.assertEqual(getattr(client,method)(f'/posts/{self.post.id}/like').status_code,401)
        self.db.add.assert_not_called()

    def test_delete_http_uses_authenticated_author_only(self):
        # FR-34: another account cannot impersonate the owner through request data.
        app.dependency_overrides[get_db] = lambda: self.db
        other = Profile(id=uuid4(), username='other', email='other@txstate.edu',
                        email_verified_at=datetime.now(timezone.utc))

        def select_owned_post(query):
            params = query.compile().params
            self.assertEqual(params['id_1'], self.post.id)
            self.assertEqual(params['author_id_1'], account.id)
            return self.post if params['author_id_1'] == self.post.author_id else None

        self.db.scalar.side_effect = select_owned_post
        with TestClient(app) as client:
            for account in (other, self.user):
                app.dependency_overrides[get_authenticated_user_id] = lambda: account.id
                self.db.get.return_value = account
                for admin in (False, True):
                    account.is_admin = admin
                    with self.subTest(owner=account.id == self.user.id, admin=admin):
                        self.db.reset_mock()
                        response = client.request('DELETE', f'/posts/{self.post.id}',
                            params={'author_id': str(self.user.id)},
                            json={'author_id': str(self.user.id)})
                        if account.id == self.user.id:
                            self.assertEqual(response.status_code, 204)
                            self.db.commit.assert_called_once()
                        else:
                            self.assertEqual(response.status_code, 404)
                            self.assertIsNone(self.post.deleted_at)
                            self.db.execute.assert_called_once()  # Only the caller's account lock.
                            self.assertIn('FOR UPDATE', str(self.db.execute.call_args.args[0]))
                            self.db.commit.assert_not_called()

    def test_invalid_attachment(self):
        self.db.scalar.side_effect=[None,self.space]
        with self.assertRaises(HTTPException) as error: create_post(PostCreate(submission_id=uuid4(),title='T',image_ids=[uuid4()]),Response(),self.user,self.db)
        self.assertEqual(error.exception.status_code,422); self.db.commit.assert_not_called()
        sql=str(self.db.scalars.call_args.args[0])
        for clause in ('image_uploads.owner_id =','image_uploads.uploaded_at IS NOT NULL','image_uploads.deleted_at IS NULL'): self.assertIn(clause,sql)

    def test_attachment_order_and_pending(self):
        uploads=[ImageUpload(id=uuid4(),owner_id=self.user.id,object_key=f'{n}.png',width=100,height=50) for n in range(2)]
        self.db.scalar.side_effect=[None,self.space]; self.db.scalars.return_value.all.return_value=uploads
        with patch('posts.routes.serialize_posts',return_value=[Mock()]): create_post(PostCreate(submission_id=uuid4(),title='T',body='B',image_ids=[uploads[1].id,uploads[0].id]),Response(),self.user,self.db)
        added=[c.args[0] for c in self.db.add.call_args_list]
        self.assertEqual((added[0].status,added[0].author_id,added[0].type),('pending',self.user.id,'image'))
        self.assertEqual([(a.position,a.image_upload_id) for a in added[1:]],[(0,uploads[1].id),(1,uploads[0].id)])
        self.db.commit.assert_called_once()

    def test_submission_retry(self):
        self.db.get.return_value = self.space
        with patch('posts.routes.serialize_posts',return_value=[Mock()]): create_post(PostCreate(submission_id=uuid4(),title='Test',body='Body'),Response(),self.user,self.db)
        self.db.add.assert_not_called(); self.db.commit.assert_not_called()
        with self.assertRaises(HTTPException) as error: create_post(PostCreate(submission_id=uuid4(),title='Changed',body='Body'),Response(),self.user,self.db)
        self.assertEqual(error.exception.status_code,409)

    def test_banned_creation(self):
        self.db.scalar.side_effect=[None,self.space]; self.db.get.return_value=Ban(space_id=self.space.id,user_id=self.user.id)
        with self.assertRaises(HTTPException) as error: create_post(PostCreate(submission_id=uuid4(),title='T',body='B'),Response(),self.user,self.db)
        self.assertEqual(error.exception.status_code,403); self.db.commit.assert_not_called()

    def test_like_unlike_retries(self):
        self.assertEqual(set_like(self.db,self.post.id,self.user,True).like_count,1)
        self.assertIn('FOR UPDATE',str(self.db.scalar.call_args.args[0]))
        self.db.get.side_effect=lambda model,key: PostLike(user_id=self.user.id,post_id=self.post.id) if model is PostLike else None
        self.assertEqual(set_like(self.db,self.post.id,self.user,True).like_count,1)
        self.assertEqual(set_like(self.db,self.post.id,self.user,False).like_count,0)
        self.db.get.side_effect=None; self.db.get.return_value=None
        self.assertEqual(set_like(self.db,self.post.id,self.user,False).like_count,0)
        self.assertEqual(self.db.execute.call_count,2)

    def test_invisible_or_removed_post_like(self):
        self.db.scalar.return_value=None
        with self.assertRaises(HTTPException) as error: set_like(self.db,self.post.id,self.user,True)
        self.assertEqual(error.exception.status_code,404)
        self.db.scalar.return_value=self.post; self.post.status='removed'
        with self.assertRaises(HTTPException) as error: set_like(self.db,self.post.id,self.user,True)
        self.assertEqual(error.exception.status_code,409); self.db.commit.assert_not_called()

    def test_like_cors(self):
        with TestClient(app) as client:
            for method in ('PUT','DELETE'):
                r=client.options(f'/posts/{self.post.id}/like',headers={'Origin':'http://localhost:3000','Access-Control-Request-Method':method,'Access-Control-Request-Headers':'authorization'})
                self.assertEqual(r.status_code,200)
