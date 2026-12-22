from django.db import migrations


def add_other_names_to_existing_forms(apps, schema_editor):
    Form = apps.get_model("applications", "Form")
    Question = apps.get_model("applications", "Question")

    for form in Form.objects.all():
        qs = list(Question.objects.filter(form=form).order_by("order", "id"))

        first_q = next(
            (q for q in qs if (q.title or "").strip().lower() in ("first name", "your first name")),
            None,
        )
        last_q = next(
            (
                q for q in qs
                if q != first_q
                and (q.title or "").strip().lower() in ("last name", "surname", "your last name")
            ),
            None,
        )
        other_q = next(
            (
                q for q in qs
                if q not in (first_q, last_q)
                and (q.title or "").strip().lower() in ("other names", "other name", "middle name")
            ),
            None,
        )
        email_q = next(
            (
                q for q in qs
                if q not in (first_q, last_q, other_q)
                and ((q.title or "").strip().lower() == "email address" or q.question_type == "email")
            ),
            None,
        )

        if first_q is None:
            first_q = Question.objects.create(
                form=form, title="First Name", question_type="text", is_required=True, order=1
            )
        else:
            Question.objects.filter(pk=first_q.pk).update(order=1, is_required=True)

        if last_q is None:
            last_q = Question.objects.create(
                form=form, title="Last Name", question_type="text", is_required=True, order=2
            )
        else:
            Question.objects.filter(pk=last_q.pk).update(order=2, is_required=True)

        if other_q is None:
            other_q = Question.objects.create(
                form=form, title="Other Names", question_type="text", is_required=False, order=3
            )
        else:
            Question.objects.filter(pk=other_q.pk).update(order=3, is_required=False)

        if email_q is None:
            email_q = Question.objects.create(
                form=form, title="Email Address", question_type="email", is_required=True, order=4
            )
        else:
            Question.objects.filter(pk=email_q.pk).update(
                order=4, is_required=True, question_type="email"
            )

        builtin_pks = {first_q.pk, last_q.pk, other_q.pk, email_q.pk}
        custom_qs = [q for q in qs if q.pk not in builtin_pks]
        for idx, cq in enumerate(custom_qs, start=5):
            if cq.order != idx:
                Question.objects.filter(pk=cq.pk).update(order=idx)


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0018_seed_default_questions_for_empty_forms"),
    ]

    operations = [
        migrations.RunPython(add_other_names_to_existing_forms, migrations.RunPython.noop),
    ]
