"""
Seed the list of course categories (theological and ministry training only).

The database is the source of truth: categories are then managed from the
admin UI. Existing categories are never renamed or deactivated here.

Usage::

    python manage.py seed_categories                 # add the missing ones
    python manage.py seed_categories --prune-unused  # also delete the categories
                                                     # that are not in the list
                                                     # AND not used by any course

A category used by at least one course is never deleted.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.courses.models import Category, Course

CATEGORIES = [
    # Bible et théologie
    "Fondements de la Foi",
    "Théologie & Doctrine",
    "Théologie Systématique",
    "Théologie Pratique",
    "Exégèse & Herméneutique",
    "Langues Bibliques",
    "Rédaction de Sermons & Études Bibliques",
    "Histoire de l'Église",
    "Apologétique",
    "Droit Canonique & Éthique",
    "Théologie de la Prospérité (Analyse Critique)",
    # Ministère pastoral et accompagnement
    "Homilétique & Prédication",
    "Pastorale & Conseil",
    "Accompagnement du Deuil",
    "Gestion de Crise (Pastorale)",
    "Santé Mentale & Bien-être",
    "Mentorat & Coaching Spirituel",
    "Relations Interpersonnelles",
    "Famille & Mariage",
    "Ministère des Enfants & Jeunesse",
    "Ministère auprès des Personnes Âgées",
    "Conduite de Petits Groupes",
    "Discipulat",
    # Culte et vie spirituelle
    "Adoration & Louange",
    "Liturgie & Célébration",
    "Art & Créativité dans le Culte",
    "Intercession & Prière",
    "Cultiver une Vie de Sainteté",
    "Prophétie & Discernement Spirituel",
    "Interprétation des Songes & Visions",
    "Libération & Guérison",
    # Mission et action sociale
    "Mission & Évangélisation",
    "Missiologie Contextuelle",
    "Action Sociale & Diaconie",
    "Impact Social Chrétien",
    "Implémentation de Programmes Communautaires",
    # Leadership et gestion de l'Église
    "Leadership Chrétien",
    "Leadership Serviteur",
    "Gouvernance d'Église",
    "Gestion du Ministère",
    "Gestion de Projet (Ministériel)",
    "Planification Stratégique pour l'Église",
    "Stratégies de Croissance de l'Église",
    "Finances & Dîme",
    "Discipline Ecclésiastique",
    "Gestion des Conflits",
    "Organisation d'Événements (Chrétiens)",
    "Sécurité & Protection (Église/Communauté)",
    "Communication & Médias",
]


class Command(BaseCommand):
    help = "Seed the course categories (theology and ministry). --prune-unused deletes unused extra ones."

    def add_arguments(self, parser):
        parser.add_argument(
            "--prune-unused",
            action="store_true",
            help="Delete the categories that are not in the list and not used by any course.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        created = 0
        for name in CATEGORIES:
            _, was_created = Category.objects.get_or_create(name=name)
            if was_created:
                created += 1

        deleted = 0
        kept_in_use: list[str] = []
        if options["prune_unused"]:
            used = set(Course.objects.exclude(category__isnull=True).values_list("category", flat=True))
            extra = Category.objects.exclude(name__in=CATEGORIES)
            kept_in_use = sorted(extra.filter(name__in=used).values_list("name", flat=True))
            deleted, _ = extra.exclude(name__in=used).delete()

        message = f"Seeding done. Categories created: {created}"
        if options["prune_unused"]:
            message += f" | deleted (unused, not in the list): {deleted}"
            message += f" | kept because used by a course: {len(kept_in_use)}"
        message += f" | total in DB: {Category.objects.count()}"
        self.stdout.write(self.style.SUCCESS(message))
        for name in kept_in_use:
            self.stdout.write(f"  kept (used by a course): {name}")
