import re

from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, SetPasswordForm

User = get_user_model()
USERNAME_REGEX = re.compile(r"^[A-Za-z0-9._-]+$")


class PortalAuthenticationForm(AuthenticationForm):
    """Allows approved participants to log in using their Username or Email and Password."""

    username = forms.CharField(
        label="Username or Email",
        max_length=254,
        widget=forms.TextInput(attrs={
            "autofocus": True,
            "autocomplete": "username",
            "placeholder": "Enter your username or email",
        }),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(attrs={
            "autocomplete": "current-password",
            "placeholder": "Enter your password",
        }),
    )

    error_messages = {
        "invalid_login": "Incorrect username/email or password. Please try again.",
        "inactive": "This account is currently inactive. Please contact the Python Weekend team.",
        "not_approved": "Access to the Participant Portal is only available to approved workshop participants.",
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        from .participants import is_approved_participant

        if not is_approved_participant(user):
            raise forms.ValidationError(
                self.error_messages["not_approved"],
                code="not_approved",
            )

    def clean(self):
        identifier = (self.cleaned_data.get("username") or "").strip()
        password = self.cleaned_data.get("password")

        if identifier and password:
            self.user_cache = authenticate(
                self.request,
                username=identifier,
                password=password,
            )
            if self.user_cache is None and "@" in identifier:
                for candidate in User.objects.filter(email__iexact=identifier):
                    authed = authenticate(
                        self.request,
                        username=candidate.username,
                        password=password,
                    )
                    if authed is not None:
                        self.user_cache = authed
                        break
            elif self.user_cache is None:
                candidate = User.objects.filter(username__iexact=identifier).first()
                if candidate is not None:
                    self.user_cache = authenticate(
                        self.request,
                        username=candidate.username,
                        password=password,
                    )

            if self.user_cache is None:
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class PortalAvatarForm(forms.Form):
    """Lets participants upload a profile photo (JPG, PNG, or WebP, max 4 MB)."""

    avatar = forms.ImageField(
        label="Profile Photo",
        required=True,
        widget=forms.FileInput(attrs={
            "accept": "image/jpeg,image/png,image/webp",
        }),
        help_text="JPG, PNG, or WebP up to 4 MB.",
    )

    def clean_avatar(self):
        from .models import validate_participant_avatar
        photo = self.cleaned_data.get("avatar")
        if photo:
            validate_participant_avatar(photo)
        return photo


class PortalProfileForm(forms.Form):
    """Lets participants update their portal login username (name & email remain read-only)."""

    username = forms.CharField(
        label="Username",
        min_length=3,
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            "autocomplete": "username",
            "placeholder": "Choose a username",
        }),
        help_text="Letters, numbers, dots (.), hyphens (-), and underscores (_) only. Used to sign in to the Participant Portal.",
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if not USERNAME_REGEX.match(username):
            raise forms.ValidationError(
                "Username may only contain letters, numbers, dots (.), hyphens (-), and underscores (_)."
            )
        if User.objects.filter(username__iexact=username).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError(
                "This username is already taken. Please choose another one."
            )
        return username


class PortalPasswordChangeForm(PasswordChangeForm):
    """Styled password change form for the Participant Portal."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].widget.attrs.update({"placeholder": "Current password"})
        self.fields["new_password1"].widget.attrs.update({"placeholder": "New password"})
        self.fields["new_password2"].widget.attrs.update({"placeholder": "Confirm new password"})


class PortalPasswordResetRequestForm(forms.Form):
    """Self-service password reset request accepting email or username."""

    identifier = forms.CharField(
        label="Email Address or Username",
        max_length=254,
        widget=forms.TextInput(attrs={
            "autofocus": True,
            "placeholder": "Enter the email you applied with",
        }),
    )


class PortalSetPasswordForm(SetPasswordForm):
    """Styled new password form for password reset confirmation."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].widget.attrs.update({"placeholder": "Enter new password"})
        self.fields["new_password2"].widget.attrs.update({"placeholder": "Confirm new password"})
