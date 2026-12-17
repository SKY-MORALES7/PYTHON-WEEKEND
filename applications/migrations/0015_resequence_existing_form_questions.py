from django.db import migrations


def resequence_all_existing_forms(apps, schema_editor):
    """Normalize existing Form questions so Full Name is #1, Email Address is #2, and custom questions are #3, #4, ..."""
    Form = apps.get_model("applications", "Form")
    Question = apps.get_model("applications", "Question")

    for form in Form.objects.all():
        qs = list(Question.objects.filter(form=form).order_by("id"))
        if not qs:
            continue

        name_q = next((q for q in qs if (q.title or "").strip().lower() == "full name"), None)
        if name_q is None:
            name_q = next((q for q in qs if (q.title or "").strip().lower() in ("your name", "name")), None)

        email_q = next(
            (q for q in qs if q != name_q and (q.title or "").strip().lower() == "email address"),
            None,
        )
        if email_q is None:
            email_q = next((q for q in qs if q != name_q and q.question_type == "email"), None)

        if name_q is None:
            name_q = Question.objects.create(
                form=form, title="Full Name", question_type="text", is_required=True, order=1
            )
        else:
            Question.objects.filter(pk=name_q.pk).update(order=1, is_required=True)

        if email_q is None:
            email_q = Question.objects.create(
                form=form, title="Email Address", question_type="email", is_required=True, order=2
            )
        else:
            Question.objects.filter(pk=email_q.pk).update(order=2, is_required=True, question_type="email")

        custom_qs = [q for q in qs if q.pk not in (name_q.pk, email_q.pk)]
        custom_qs.sort(key=lambda q: (q.order if q.order >= 3 else 9999, q.pk))

        for idx, cq in enumerate(custom_qs, start=3):
            if cq.order != idx:
                Question.objects.filter(pk=cq.pk).update(order=idx)


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0014_backfill_event_workshop_type"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="question",
            options={"ordering": ["order", "id"], "verbose_name": "Question", "verbose_name_plural": "Questions"},
        ),
        migrations.RunPython(resequence_all_existing_forms, reverse_noop),
    ]
