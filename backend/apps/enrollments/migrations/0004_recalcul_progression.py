"""29c : remet à jour les pourcentages devenus faux quand un cours a changé.

Même calcul que services._calculate_progress_percentage (leçons faites et quiz
réussis sur le total), recopié ici pour ne pas dépendre du code actuel.
Les cours terminés (certificat obtenu) restent à 100 %.
"""
from django.db import migrations


def recalculer(apps, schema_editor):
    Enrollment = apps.get_model("enrollments", "Enrollment")
    CourseLesson = apps.get_model("courses", "CourseLesson")
    CourseTest = apps.get_model("courses", "CourseTest")

    cache = {}

    def items(course_id):
        if course_id not in cache:
            lessons = set(
                CourseLesson.objects.filter(section__course_id=course_id).values_list("id", flat=True)
            )
            tests = set(
                CourseTest.objects.filter(section__course_id=course_id, questions__isnull=False)
                .values_list("id", flat=True)
                .distinct()
            )
            cache[course_id] = (lessons, tests)
        return cache[course_id]

    for enrollment in Enrollment.objects.filter(completed_at__isnull=True):
        lessons, tests = items(enrollment.course_id)
        total = len(lessons) + len(tests)
        if total == 0:
            value = 0.0
        else:
            passed = {a.get("test_id") for a in (enrollment.test_attempts or []) if a.get("passed")}
            done = len(lessons & set(enrollment.completed_lessons or [])) + len(tests & passed)
            value = round(done / total * 100, 1)
        if value != enrollment.progress_percentage:
            Enrollment.objects.filter(pk=enrollment.pk).update(progress_percentage=value)


class Migration(migrations.Migration):

    dependencies = [
        ("enrollments", "0003_certificatesettings"),
        ("courses", "0005_move_video_lesson_urls"),
    ]

    operations = [migrations.RunPython(recalculer, migrations.RunPython.noop)]
