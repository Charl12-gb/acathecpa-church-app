from __future__ import annotations

from rest_framework import serializers

from apps.accounts.serializers import PublicUserSerializer

from .models import Content


class ContentSerializer(serializers.ModelSerializer):
    author_id = serializers.IntegerField(read_only=True)
    author_name = serializers.CharField(source="author.name", read_only=True)
    author = PublicUserSerializer(read_only=True)

    class Meta:
        model = Content
        fields = [
            "id",
            "title",
            "description",
            "content_body",
            "type",
            "format",
            "media_url",
            "is_premium",
            "price",
            "status",
            "tags",
            "author",
            "author_id",
            "author_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "author", "author_id", "author_name", "created_at", "updated_at"]


class ContentWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Content
        fields = [
            "title",
            "description",
            "content_body",
            "type",
            "format",
            "media_url",
            "is_premium",
            "price",
            "status",
            "tags",
        ]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        # Premium means paid: a premium content needs a real price.
        if self.instance is None or "price" in attrs or "is_premium" in attrs:
            is_premium = attrs.get("is_premium", getattr(self.instance, "is_premium", False))
            price = attrs.get("price", getattr(self.instance, "price", None))
            if price is not None and price < 0:
                raise serializers.ValidationError({"price": "Le prix ne peut pas être négatif."})
            if is_premium and not price:
                raise serializers.ValidationError({
                    "price": "Indiquez un prix supérieur à 0 pour un contenu premium, ou décochez « Contenu premium ».",
                })
            if not is_premium and "price" in attrs:
                attrs["price"] = None
        return attrs
