from __future__ import annotations

from dataclasses import dataclass

from django.core.exceptions import ValidationError

from profiles.models import Follow, FollowRequest, Profile


@dataclass
class FollowToggleResult:
    is_following: bool
    request_pending: bool
    followers_count: int


def toggle_follow(*, viewer: Profile, target: Profile) -> FollowToggleResult:
    """Toggle follow / cancel pending request / create follow or request."""
    if target.pk == viewer.pk:
        raise ValidationError('Нельзя подписаться на себя')

    follow = Follow.objects.filter(user=viewer, following=target).first()
    pending = FollowRequest.objects.filter(from_user=viewer, to_user=target).first()
    is_following = False
    request_pending = False

    if follow:
        follow.delete()
        if pending:
            pending.delete()
    elif pending:
        pending.delete()
    else:
        they_follow_me = Follow.objects.filter(
            user=target, following=viewer,
        ).exists()
        if target.is_public or they_follow_me:
            Follow.objects.create(user=viewer, following=target)
            is_following = True
            from notifications.tasks import notify_new_follower_task

            notify_new_follower_task.delay(target.pk, viewer.pk)
        else:
            FollowRequest.objects.create(from_user=viewer, to_user=target)
            request_pending = True
            from notifications.tasks import notify_follow_request_task

            notify_follow_request_task.delay(target.pk, viewer.pk)

    return FollowToggleResult(
        is_following=is_following,
        request_pending=request_pending,
        followers_count=target.followers.count(),
    )


def accept_follow_request(*, follow_request: FollowRequest) -> None:
    from_user = follow_request.from_user
    to_user = follow_request.to_user
    Follow.objects.get_or_create(
        user=from_user,
        following=to_user,
    )
    follow_request.delete()
    from notifications.tasks import notify_follow_accepted_task

    notify_follow_accepted_task.delay(from_user.pk, to_user.pk)


def reject_follow_request(*, follow_request: FollowRequest) -> None:
    follow_request.delete()


def remove_follower(*, owner: Profile, follower: Profile) -> None:
    """Remove a follower from the owner's followers list."""
    if follower.pk == owner.pk:
        raise ValidationError('Нельзя удалить себя из подписчиков')

    deleted, _ = Follow.objects.filter(user=follower, following=owner).delete()
    if not deleted:
        raise Follow.DoesNotExist
