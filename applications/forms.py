from django import forms
from .models import Form, Question, Answer


class DynamicApplicationForm(forms.Form):
    """
    Dynamically builds a Django form from the Questions
    attached to an applications.Form instance.
    """

    def __init__(self, *args, application_form=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.application_form = application_form
        if application_form is None:
            return

        # Order questions so built-in First Name (#1), Last Name (#2), Other Names (#3, optional),
        # and Email Address (#4) always appear first, followed by workshop/custom questions (#5, #6, ...)
        questions = list(application_form.questions.all())

        def question_sort_key(q):
            if q.is_builtin_first_name:
                return (0, q.order, q.pk)
            if q.is_builtin_last_name:
                return (1, q.order, q.pk)
            if q.is_builtin_other_names:
                return (2, q.order, q.pk)
            if q.is_builtin_email:
                return (3, q.order, q.pk)
            return (4, q.order, q.pk)

        questions.sort(key=question_sort_key)

        for question in questions:
            field_name = f"question_{question.pk}"
            if question.question_type == "paragraph":
                self.fields[field_name] = forms.CharField(
                    label=question.title,
                    help_text=question.help_text,
                    required=question.is_required,
                    widget=forms.Textarea(attrs={"rows": 4}),
                )
            elif question.question_type == "email":
                self.fields[field_name] = forms.EmailField(
                    label=question.title,
                    help_text=question.help_text,
                    required=question.is_required,
                )
            elif question.question_type == "url":
                self.fields[field_name] = forms.URLField(
                    label=question.title,
                    help_text=question.help_text,
                    required=question.is_required,
                )
            elif question.question_type == "number":
                self.fields[field_name] = forms.IntegerField(
                    label=question.title,
                    help_text=question.help_text,
                    required=question.is_required,
                )
            elif question.question_type == "choices":
                choices_list = [
                    (c.strip(), c.strip())
                    for c in question.choices.splitlines()
                    if c.strip()
                ]
                self.fields[field_name] = forms.ChoiceField(
                    label=question.title,
                    help_text=question.help_text,
                    required=question.is_required,
                    choices=[("", "---------")] + choices_list,
                )
            else:  # default: text
                self.fields[field_name] = forms.CharField(
                    label=question.title,
                    help_text=question.help_text,
                    required=question.is_required,
                )

        self.fields["agree_terms"] = forms.BooleanField(
            required=True,
            label="I agree to the Terms and Conditions",
            error_messages={
                "required": "You must agree to the Terms and Conditions before submitting your application.",
            },
        )

    def save_answers(self, applicant_email, application=None):
        """Persist answers for every question."""
        answers = []
        for question in self.application_form.questions.all():
            field_name = f"question_{question.pk}"
            value = self.cleaned_data.get(field_name, "")
            answer = Answer.objects.create(
                application=application,
                question=question,
                applicant_email=applicant_email,
                answer=str(value),
            )
            answers.append(answer)
        return answers
