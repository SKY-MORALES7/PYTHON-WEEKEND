from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, SetPasswordForm

User = get_user_model()


class PortalAuthenticationForm(AuthenticationForm):
    """Allows participants to log in using either their Username or Email address."""

    username = forms.CharField(
        label="Username or Email",
        max_length=254,
        widget=forms.TextInput(attrs={
            "autofocus": True,
            "autocomplete": "username",
            "placeholder": "e.g. Ada4821 or ada@example.com",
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
            lookup_username = identifier
            if "@" in identifier:
                matched_user = User.objects.filter(email__iexact=identifier).first()
                if matched_user:
                    lookup_username = matched_user.username

            self.user_cache = authenticate(
                self.request,
                username=lookup_username,
                password=password,
            )
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class PortalProfileForm(forms.Form):
    """Lets participants update their display name."""

    first_name = forms.CharField(
        label="First Name",
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "Your first name"}),
    )
    last_name = forms.CharField(
        label="Last Name",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Your last name"}),
    )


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
