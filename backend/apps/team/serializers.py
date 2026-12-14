from rest_framework import serializers

from .models import TeamMember
from .validators import clean_social_links


class TeamMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = TeamMember
        fields = (
            "id", "name", "title", "photo_url", "bio",
            "social_links", "order", "is_active",
            "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")
        extra_kwargs = {
            "name": {"error_messages": {"blank": "Le nom est requis.", "required": "Le nom est requis."}},
            "title": {"error_messages": {"blank": "La fonction est requise.", "required": "La fonction est requise."}},
        }

    def validate_social_links(self, value):
        return clean_social_links(value)
