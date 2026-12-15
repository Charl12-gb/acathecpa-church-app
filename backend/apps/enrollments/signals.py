"""Progression des inscrits tenue à jour quand le contenu d'un cours change (29c).

Une leçon ajoutée ou retirée, un quiz qui reçoit ses premières questions ou qui
disparaît : le total change, donc le pourcentage de chaque inscrit aussi.
"""
from __future__ import annotations

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.courses.models import CourseLesson, CourseSection, CourseTest, TestQuestion

from .services import refresh_course_progress


def _course_of_section(section_id):
    return CourseSection.objects.filter(pk=section_id).values_list("course_id", flat=True).first()


def _course_of_test(test_id):
    return (
        CourseTest.objects.filter(pk=test_id).values_list("section__course_id", flat=True).first()
    )


@receiver(post_save, sender=CourseLesson)
def lesson_saved(sender, instance, created, **kwargs):
    if created and not kwargs.get("raw"):
        refresh_course_progress(_course_of_section(instance.section_id))


@receiver(post_delete, sender=CourseLesson)
def lesson_deleted(sender, instance, **kwargs):
    refresh_course_progress(_course_of_section(instance.section_id))


@receiver(post_save, sender=TestQuestion)
def question_saved(sender, instance, created, **kwargs):
    if created and not kwargs.get("raw"):
        refresh_course_progress(_course_of_test(instance.test_id))


@receiver(post_delete, sender=TestQuestion)
def question_deleted(sender, instance, **kwargs):
    refresh_course_progress(_course_of_test(instance.test_id))


@receiver(post_delete, sender=CourseTest)
def test_deleted(sender, instance, **kwargs):
    refresh_course_progress(_course_of_section(instance.section_id))
