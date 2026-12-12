from django import template

from applications.participants import (
    get_participant_avatar_url,
    get_participant_initials,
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
