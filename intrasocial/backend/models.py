"""Object-Oriented domain models for IntraSocial."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, Optional

import bcrypt


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "user": frozenset(
        {
            "post:create",
            "post:read",
            "post:modify_own",
            "comment:create",
            "comment:delete_own",
            "like:toggle",
            "message:send",
            "user:update_own",
        }
    ),
    "moderator": frozenset(
        {
            "post:create",
            "post:read",
            "post:modify_own",
            "post:delete_any",
            "comment:create",
            "comment:delete_own",
            "comment:delete_any",
            "like:toggle",
            "message:send",
            "user:update_own",
        }
    ),
    "admin": frozenset({"*"}),
}


class User:
    """Represents a registered IntraSocial user with role-based permissions."""

    VALID_ROLES = ("user", "moderator", "admin")

    def __init__(
        self,
        user_id: Optional[int],
        username: str,
        email: str,
        password_hash: str,
        profile_picture: str = "",
        bio: str = "",
        role: str = "user",
        is_active: bool = True,
        created_at: Optional[str] = None,
    ) -> None:
        self._user_id: Optional[int] = user_id
        self.username = username
        self.email = email
        self._password_hash: str = password_hash
        self.profile_picture = profile_picture
        self.bio = bio
        self.role = role
        self._is_active: bool = bool(is_active)
        self._created_at: str = created_at or utc_now_iso()
        self._posts: list[Post] = []

    @property
    def user_id(self) -> Optional[int]:
        return self._user_id

    @user_id.setter
    def user_id(self, value: Optional[int]) -> None:
        if value is None or value <= 0:
            raise ValueError("user_id must be a positive integer.")
        self._user_id = value

    @property
    def username(self) -> str:
        return self._username

    @username.setter
    def username(self, value: str) -> None:
        cleaned = (value or "").strip()
        if len(cleaned) < 3 or len(cleaned) > 32:
            raise ValueError("Username must be between 3 and 32 characters.")
        self._username = cleaned

    @property
    def email(self) -> str:
        return self._email

    @email.setter
    def email(self, value: str) -> None:
        cleaned = (value or "").strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid email address.")
        self._email = cleaned

    @property
    def password_hash(self) -> str:
        return self._password_hash

    @property
    def profile_picture(self) -> str:
        return self._profile_picture

    @profile_picture.setter
    def profile_picture(self, value: Optional[str]) -> None:
        self._profile_picture = (value or "").strip()

    @property
    def bio(self) -> str:
        return self._bio

    @bio.setter
    def bio(self, value: Optional[str]) -> None:
        cleaned = (value or "").strip()
        if len(cleaned) > 300:
            raise ValueError("Bio cannot exceed 300 characters.")
        self._bio = cleaned

    @property
    def role(self) -> str:
        return self._role

    @role.setter
    def role(self, value: str) -> None:
        normalized = (value or "user").strip().lower()
        if normalized not in self.VALID_ROLES:
            raise ValueError(f"Role must be one of {self.VALID_ROLES}.")
        self._role = normalized

    @property
    def is_active(self) -> bool:
        return self._is_active

    @is_active.setter
    def is_active(self, value: bool) -> None:
        self._is_active = bool(value)

    @property
    def created_at(self) -> str:
        return self._created_at

    @property
    def posts(self) -> list[Post]:
        return list(self._posts)

    def set_password(self, plain_password: str) -> None:
        """Hash and store a new password using bcrypt."""
        if not plain_password or len(plain_password) < 6:
            raise ValueError("Password must be at least 6 characters long.")
        encoded = plain_password.encode("utf-8")
        if len(encoded) > 72:
            raise ValueError("Password cannot exceed 72 bytes.")
        hashed = bcrypt.hashpw(encoded, bcrypt.gensalt())
        self._password_hash = hashed.decode("utf-8")

    def verify_password(self, plain_password: str) -> bool:
        """Verify a plaintext password against the stored bcrypt hash."""
        if not plain_password or not self._password_hash:
            return False
        encoded = plain_password.encode("utf-8")
        if len(encoded) > 72:
            return False
        try:
            return bcrypt.checkpw(
                encoded,
                self._password_hash.encode("utf-8"),
            )
        except ValueError:
            return False

    def is_admin(self) -> bool:
        """Return True when the user holds the admin role."""
        return self._role == "admin"

    def has_permission(self, permission: str) -> bool:
        """Check whether the user's role grants the requested permission."""
        perms = ROLE_PERMISSIONS.get(self._role, frozenset())
        return "*" in perms or permission in perms

    def can_modify_resource(self, owner_id: int, any_permission: str = "post:delete_any") -> bool:
        """Return True if user owns the resource or holds elevated permission."""
        if not self._is_active:
            return False
        if self._user_id is not None and self._user_id == owner_id:
            return True
        return self.is_admin() or self.has_permission(any_permission)

    def add_post(self, post: Post) -> None:
        """Associate a Post object with this user."""
        if self._user_id is not None and post.user_id != self._user_id:
            raise ValueError("Post user_id does not match this User.")
        self._posts.append(post)

    def to_dict(self, include_private: bool = False) -> dict[str, Any]:
        """Serialize user attributes for API responses."""
        data: dict[str, Any] = {
            "user_id": self._user_id,
            "username": self._username,
            "profile_picture": self._profile_picture,
            "bio": self._bio,
            "role": self._role,
            "is_active": self._is_active,
            "created_at": self._created_at,
        }
        if include_private:
            data["email"] = self._email
        return data

    @classmethod
    def from_row(cls, row: Any) -> User:
        """Construct a User instance from a SQLite row mapping."""
        return cls(
            user_id=row["user_id"],
            username=row["username"],
            email=row["email"],
            password_hash=row["password_hash"],
            profile_picture=row["profile_picture"] or "",
            bio=row["bio"] or "",
            role=row["role"] or "user",
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
        )

    def __repr__(self) -> str:
        return f"User(user_id={self._user_id}, username={self._username!r}, role={self._role!r})"


class Comment:
    """Represents a comment attached to a post."""

    def __init__(
        self,
        comment_id: Optional[int],
        post_id: int,
        user_id: int,
        content: str,
        created_at: Optional[str] = None,
        author_username: str = "",
        author_profile_picture: str = "",
    ) -> None:
        self._comment_id: Optional[int] = comment_id
        self._post_id: int = int(post_id)
        self._user_id: int = int(user_id)
        self.content = content
        self._created_at: str = created_at or utc_now_iso()
        self.author_username: str = author_username
        self.author_profile_picture: str = author_profile_picture

    @property
    def comment_id(self) -> Optional[int]:
        return self._comment_id

    @property
    def post_id(self) -> int:
        return self._post_id

    @property
    def user_id(self) -> int:
        return self._user_id

    @property
    def content(self) -> str:
        return self._content

    @content.setter
    def content(self, value: str) -> None:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("Comment content cannot be empty.")
        if len(cleaned) > 1000:
            raise ValueError("Comment cannot exceed 1000 characters.")
        self._content = cleaned

    @property
    def created_at(self) -> str:
        return self._created_at

    def belongs_to(self, user_id: int) -> bool:
        return self._user_id == user_id

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self._comment_id,
            "post_id": self._post_id,
            "user_id": self._user_id,
            "content": self._content,
            "created_at": self._created_at,
            "author_username": self.author_username,
            "author_profile_picture": self.author_profile_picture,
        }

    @classmethod
    def from_row(cls, row: Any) -> Comment:
        keys = row.keys() if hasattr(row, "keys") else ()
        return cls(
            comment_id=row["comment_id"],
            post_id=row["post_id"],
            user_id=row["user_id"],
            content=row["content"],
            created_at=row["created_at"],
            author_username=row["author_username"] if "author_username" in keys else "",
            author_profile_picture=(
                row["author_profile_picture"]
                if "author_profile_picture" in keys
                else ""
            ),
        )


class Post:
    """Represents a social media post with likes and comments relationships."""

    def __init__(
        self,
        post_id: Optional[int],
        user_id: int,
        content: str = "",
        image_path: str = "",
        created_at: Optional[str] = None,
        likes: Optional[Iterable[int]] = None,
        updated_at: str = "",
        author_username: str = "",
        author_profile_picture: str = "",
        comments: Optional[list[Comment]] = None,
    ) -> None:
        self._post_id: Optional[int] = post_id
        self._user_id: int = int(user_id)
        self._content: str = ""
        self._image_path: str = (image_path or "").strip()
        self.set_body(content, self._image_path)
        self._created_at: str = created_at or utc_now_iso()
        self._updated_at: str = updated_at or ""
        self._likes: set[int] = set(int(uid) for uid in (likes or []))
        self._comments: list[Comment] = list(comments or [])
        self.author_username: str = author_username
        self.author_profile_picture: str = author_profile_picture

    def set_body(self, content: str, image_path: Optional[str] = None) -> None:
        cleaned = (content or "").strip()
        img = (self._image_path if image_path is None else image_path).strip()
        if not cleaned and not img:
            raise ValueError("A post must contain text content or an image.")
        if len(cleaned) > 2000:
            raise ValueError("Post content cannot exceed 2000 characters.")
        self._content = cleaned
        self._image_path = img

    @property
    def post_id(self) -> Optional[int]:
        return self._post_id

    @property
    def user_id(self) -> int:
        return self._user_id

    @property
    def content(self) -> str:
        return self._content

    @content.setter
    def content(self, value: str) -> None:
        self.set_body(value, self._image_path)
        self._updated_at = utc_now_iso()

    @property
    def image_path(self) -> str:
        return self._image_path

    @image_path.setter
    def image_path(self, value: str) -> None:
        self.set_body(self._content, value)
        self._updated_at = utc_now_iso()

    @property
    def created_at(self) -> str:
        return self._created_at

    @property
    def updated_at(self) -> str:
        return self._updated_at

    @property
    def likes(self) -> list[int]:
        return sorted(self._likes)

    @property
    def like_count(self) -> int:
        return len(self._likes)

    @property
    def comments(self) -> list[Comment]:
        return list(self._comments)

    @property
    def comment_count(self) -> int:
        return len(self._comments)

    def add_like(self, user_id: int) -> bool:
        """Add a like by user_id. Returns True if newly added."""
        uid = int(user_id)
        if uid in self._likes:
            return False
        self._likes.add(uid)
        return True

    def remove_like(self, user_id: int) -> bool:
        """Remove a like by user_id. Returns True if it existed."""
        uid = int(user_id)
        if uid not in self._likes:
            return False
        self._likes.remove(uid)
        return True

    def is_liked_by(self, user_id: Optional[int]) -> bool:
        if user_id is None:
            return False
        return int(user_id) in self._likes

    def add_comment(self, comment: Comment) -> None:
        """Attach a Comment object to this post."""
        if self._post_id is not None and comment.post_id != self._post_id:
            raise ValueError("Comment post_id does not match this Post.")
        self._comments.append(comment)

    def to_dict(
        self,
        viewer_id: Optional[int] = None,
        comment_count_override: Optional[int] = None,
    ) -> dict[str, Any]:
        return {
            "post_id": self._post_id,
            "user_id": self._user_id,
            "content": self._content,
            "image_path": self._image_path,
            "created_at": self._created_at,
            "updated_at": self._updated_at,
            "likes": self.likes,
            "like_count": self.like_count,
            "is_liked": self.is_liked_by(viewer_id),
            "comment_count": (
                comment_count_override
                if comment_count_override is not None
                else self.comment_count
            ),
            "comments": [c.to_dict() for c in self._comments],
            "author_username": self.author_username,
            "author_profile_picture": self.author_profile_picture,
        }

    @classmethod
    def from_row(
        cls,
        row: Any,
        likes: Optional[Iterable[int]] = None,
        comments: Optional[list[Comment]] = None,
    ) -> Post:
        keys = row.keys() if hasattr(row, "keys") else ()
        return cls(
            post_id=row["post_id"],
            user_id=row["user_id"],
            content=row["content"] or "",
            image_path=row["image_path"] or "",
            created_at=row["created_at"],
            likes=likes,
            updated_at=row["updated_at"] if "updated_at" in keys else "",
            author_username=row["author_username"] if "author_username" in keys else "",
            author_profile_picture=(
                row["author_profile_picture"]
                if "author_profile_picture" in keys
                else ""
            ),
            comments=comments,
        )


class Message:
    """Represents a private message exchanged between two users."""

    def __init__(
        self,
        message_id: Optional[int],
        sender_id: int,
        receiver_id: int,
        content: str,
        timestamp: Optional[str] = None,
        is_read: bool = False,
        sender_username: str = "",
        receiver_username: str = "",
    ) -> None:
        if int(sender_id) == int(receiver_id):
            raise ValueError("Sender and receiver cannot be the same user.")
        self._message_id: Optional[int] = message_id
        self._sender_id: int = int(sender_id)
        self._receiver_id: int = int(receiver_id)
        self.content = content
        self._timestamp: str = timestamp or utc_now_iso()
        self._is_read: bool = bool(is_read)
        self.sender_username: str = sender_username
        self.receiver_username: str = receiver_username

    @property
    def message_id(self) -> Optional[int]:
        return self._message_id

    @property
    def sender_id(self) -> int:
        return self._sender_id

    @property
    def receiver_id(self) -> int:
        return self._receiver_id

    @property
    def content(self) -> str:
        return self._content

    @content.setter
    def content(self, value: str) -> None:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("Message content cannot be empty.")
        if len(cleaned) > 2000:
            raise ValueError("Message cannot exceed 2000 characters.")
        self._content = cleaned

    @property
    def timestamp(self) -> str:
        return self._timestamp

    @property
    def is_read(self) -> bool:
        return self._is_read

    def mark_as_read(self) -> None:
        """Mark this message as read."""
        self._is_read = True

    def involves(self, user_id: int) -> bool:
        uid = int(user_id)
        return self._sender_id == uid or self._receiver_id == uid

    def partner_for(self, user_id: int) -> int:
        uid = int(user_id)
        if uid == self._sender_id:
            return self._receiver_id
        if uid == self._receiver_id:
            return self._sender_id
        raise ValueError("User is not a participant in this message.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self._message_id,
            "sender_id": self._sender_id,
            "receiver_id": self._receiver_id,
            "content": self._content,
            "timestamp": self._timestamp,
            "is_read": self._is_read,
            "sender_username": self.sender_username,
            "receiver_username": self.receiver_username,
        }

    @classmethod
    def from_row(cls, row: Any) -> Message:
        keys = row.keys() if hasattr(row, "keys") else ()
        return cls(
            message_id=row["message_id"],
            sender_id=row["sender_id"],
            receiver_id=row["receiver_id"],
            content=row["content"],
            timestamp=row["timestamp"],
            is_read=bool(row["is_read"]),
            sender_username=row["sender_username"] if "sender_username" in keys else "",
            receiver_username=(
                row["receiver_username"] if "receiver_username" in keys else ""
            ),
        )
