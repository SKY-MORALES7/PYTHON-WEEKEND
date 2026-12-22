from django.db import migrations


DEFAULT_WORKSHOP_QUESTIONS = (
    ("Your phone number", "text", "Include your country prefix", "", True, 4),
    ("Where are you from?", "text", "City, Country", "", True, 5),
    ("How old are you?", "number", "", "", False, 6),
    (
        "Which operating system do you use?",
        "choices",
        "",
        "macOS\nWindows\nLinux",
        True,
        7,
    ),
    (
        "What is your current level of experience with programming?",
        "choices",
        "",
        (
            "I'm a total beginner, I don't know anything about it\n"
            "I've tried some HTML or CSS before\n"
            "I've tried some JavaScript before\n"
            "I've done a few lessons of Python\n"
            "I've built a website before\n"
            "I work as a programmer"
        ),
        True,
        8,
    ),
    (
        "If you checked anything other than beginner, could you tell us a bit more about your programming knowledge?",
        "paragraph",
        "",
        "",
        False,
        9,
    ),
    (
        "What is your current occupation?",
        "paragraph",
        "What is your current job? Are you a student?",
        "",
        True,
        10,
    ),
    (
        "Why do you want to attend the workshop?",
        "paragraph",
        "Tell us about your motivations and aspirations.",
        "",
        True,
        11,
    ),
    (
        "How are you planning to share what you've learnt with others?",
        "paragraph",
        (
            "Python Weekend is a volunteer-run organisation and we look for people who are active "
            "and can help us grow the community — by organising an event in your city, talking about "
            "Python Weekend at local meetups, writing a blog, or simply teaching your friends."
        ),
        "",
        False,
        12,
    ),
    (
        "How did you hear about Python Weekend?",
        "choices",
        "",
        "Facebook\nTwitter / X\nInstagram\nLinkedIn\nFrom a friend\nLocal tech community\nOther",
        False,
        13,
    ),
)

BUILTIN_TITLES = {"first name", "your first name", "last name", "surname", "your last name", "email address", "email", "your email"}


def seed_default_questions_for_empty_forms(apps, schema_editor):
    Form = apps.get_model("applications", "Form")
    Question = apps.get_model("applications", "Question")

    for form in Form.objects.all():
        qs = list(Question.objects.filter(form=form))
        non_builtin = [
            q for q in qs
            if (q.title or "").strip().lower() not in BUILTIN_TITLES
        ]
        if non_builtin:
            continue

        for q_title, q_type, q_help, q_choices, q_req, q_order in DEFAULT_WORKSHOP_QUESTIONS:
            Question.objects.create(
                form=form,
                title=q_title,
                question_type=q_type,
                help_text=q_help,
                choices=q_choices,
                is_required=q_req,
                order=q_order,
            )


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0017_split_fullname_and_default_questions"),
    ]

    operations = [
        migrations.RunPython(seed_default_questions_for_empty_forms, migrations.RunPython.noop),
    ]
