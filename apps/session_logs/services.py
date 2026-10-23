from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import User
from reviews.models import Review

from .constants import LEARN_TO_DEBT
from .models import SessionLog


def _require_status(session, expected):
    if session.status != expected:
        raise ValidationError(
            {"status": f"Ожидался статус {expected}, сейчас {session.status}."}
        )


@transaction.atomic
def accept_session(session, user):
    """Peer принимает оффер. Offerer принять свой оффер не может."""
    # Лочим строку: конкурентные accept/cancel у обоих в руках статус OFFERED,
    # без лока last-write-wins — отменённая сессия может стать ACCEPTED.
    session = SessionLog.objects.select_for_update().get(pk=session.pk)
    _require_status(session, SessionLog.Status.OFFERED)
    if user.pk == session.offered_by_id:
        raise ValidationError({"detail": "Нельзя принять собственное предложение."})
    if user.pk not in (session.mentor_id, session.student_id):
        raise ValidationError({"detail": "Вы не участник этой сессии."})
    if session.student.karma_debt > 0:
        raise ValidationError({"detail": "Ученик не может заниматься при карм-долге."})
    session.status = SessionLog.Status.ACCEPTED
    session.save(update_fields=["status"])
    return session


@transaction.atomic
def end_session(session, user):
    session = SessionLog.objects.select_for_update().get(pk=session.pk)
    _require_status(session, SessionLog.Status.ACCEPTED)
    if user.pk not in (session.mentor_id, session.student_id):
        raise ValidationError({"detail": "Вы не участник этой сессии."})
    session.status = SessionLog.Status.RATING_PENDING
    session.ended_at = timezone.now()
    session.save(update_fields=["status", "ended_at"])
    return session


@transaction.atomic
def cancel_session(session, user):
    session = SessionLog.objects.select_for_update().get(pk=session.pk)
    _require_status(session, SessionLog.Status.OFFERED)
    if user.pk not in (session.mentor_id, session.student_id):
        raise ValidationError({"detail": "Вы не участник этой сессии."})
    session.status = SessionLog.Status.CANCELLED
    session.save(update_fields=["status"])
    return session


@transaction.atomic
def complete_session(session):
    session = SessionLog.objects.select_for_update().get(pk=session.pk)
    if session.status == SessionLog.Status.COMPLETED:
        return session
    if Review.objects.filter(session=session).count() < 2:
        return session

    session.status = SessionLog.Status.COMPLETED
    session.save(update_fields=["status"])

    student = User.objects.select_for_update().get(pk=session.student_id)
    mentor = User.objects.select_for_update().get(pk=session.mentor_id)

    student.learn_unpaid += 1
    if student.learn_unpaid >= LEARN_TO_DEBT:
        student.karma_debt += 1
        student.learn_unpaid = 0
    student.save(update_fields=["learn_unpaid", "karma_debt"])

    if mentor.karma_debt > 0:
        mentor.karma_debt -= 1
        mentor.save(update_fields=["karma_debt"])

    return session


@transaction.atomic
def confirm_session(session, user):
    session = SessionLog.objects.select_for_update().get(pk=session.pk)
    if session.status == SessionLog.Status.COMPLETED:
        return session
    _require_status(session, SessionLog.Status.RATING_PENDING)

    if user.pk not in (session.mentor_id, session.student_id):
        raise ValidationError({"detail": "Вы не участник этой сессии."})
    if not Review.objects.filter(session=session, from_user=user).exists():
        raise ValidationError({"detail": "Сначала оставьте отзыв по этой сессии."})

    if user.pk == session.mentor_id:
        session.mentor_confirmed = True
    else:
        session.student_confirmed = True

    session.save(update_fields=["mentor_confirmed", "student_confirmed"])
    if session.mentor_confirmed and session.student_confirmed:
        return complete_session(session)
    return session
