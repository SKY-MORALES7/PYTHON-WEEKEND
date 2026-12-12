from django import template

from applications.participants import (
    get_participant_avatar_url,
    get_participant_initials,
)

register = template.Library()


@register.simple_tag
def participant_avatar_url(user):
    return get_participant_avatar_url(user)


@register.simple_tag
def participant_initials(user):
    return get_participant_initials(user)
