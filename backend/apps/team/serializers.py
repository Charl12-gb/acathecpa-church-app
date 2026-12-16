from rest_framework import serializers

from .models import TeamMember
from .validators import clean_photo_url, clean_social_links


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

    def validate_photo_url(self, value):
        # Une photo déjà enregistrée reste acceptée telle quelle (anciennes fiches).
        if self.instance is not None and value == self.instance.photo_url:
            return value
        return clean_photo_url(value)

