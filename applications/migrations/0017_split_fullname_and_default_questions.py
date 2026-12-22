from django.db import migrations


def split_full_name_on_existing_forms(apps, schema_editor):
    Form = apps.get_model("applications", "Form")
    Question = apps.get_model("applications", "Question")

    for form in Form.objects.all():
        qs = list(Question.objects.filter(form=form).order_by("order", "id"))

        first_q = next(
            (q for q in qs if (q.title or "").strip().lower() in ("first name", "your first name")),
            None,
        )
        if first_q is None:
            legacy_name_q = next(
                (q for q in qs if (q.title or "").strip().lower() in ("full name", "your name", "name")),
                None,
            )
            if legacy_name_q is not None:
                Question.objects.filter(pk=legacy_name_q.pk).update(
                    title="First Name", question_type="text", is_required=True, order=1
                )
                first_q = legacy_name_q
            else:
                first_q = Question.objects.create(
                    form=form,
                    title="First Name",
                    question_type="text",
                    is_required=True,
                    order=1,
                )
        else:
            Question.objects.filter(pk=first_q.pk).update(order=1, is_required=True)

        last_q = next(
            (
                q for q in qs
                if q.pk != first_q.pk
                and (q.title or "").strip().lower() in ("last name", "surname", "your last name")
            ),
            None,
        )
        if last_q is None:
            last_q = Question.objects.create(
                form=form,
                title="Last Name",
                question_type="text",
                is_required=True,
                order=2,
            )
        else:
            Question.objects.filter(pk=last_q.pk).update(order=2, is_required=True)

        email_q = next(
            (
                q for q in qs
                if q.pk not in (first_q.pk, last_q.pk)
                and (q.title or "").strip().lower() == "email address"
            ),
            None,
        )
        if email_q is None:
            email_q = next(
                (
                    q for q in qs
                    if q.pk not in (first_q.pk, last_q.pk) and q.question_type == "email"
                ),
                None,
            )
        if email_q is None:
            email_q = Question.objects.create(
                form=form,
                title="Email Address",
                question_type="email",
                is_required=True,
                order=3,
            )
        else:
            Question.objects.filter(pk=email_q.pk).update(
                order=3, is_required=True, question_type="email"
            )

        builtin_pks = {first_q.pk, last_q.pk, email_q.pk}
        custom_qs = [q for q in qs if q.pk not in builtin_pks]
        for idx, cq in enumerate(custom_qs, start=4):
            if cq.order != idx:
                Question.objects.filter(pk=cq.pk).update(order=idx)


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0016_organizerapplication_proposed_fields"),
    ]

    operations = [
        migrations.RunPython(split_full_name_on_existing_forms, migrations.RunPython.noop),
    ]
