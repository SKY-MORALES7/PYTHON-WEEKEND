from django import template

from applications.participants import (
    get_participant_avatar_url,
    get_participant_initials,
    get_unread_notification_count,
    participant_must_change_password,
)

register = template.Library()


@register.simple_tag
def participant_avatar_url(user):
    return get_participant_avatar_url(user)


@register.simple_tag
def participant_initials(user):
    return get_participant_initials(user)


@register.simple_tag
def must_change_password(user):
    return participant_must_change_password(user)


@register.simple_tag
def unread_notification_count(user):
    return get_unread_notification_count(user)
