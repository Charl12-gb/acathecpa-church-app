from django.contrib import admin

from .models import AIActionCost, AICreditBatch, AIPlan, AIUsage


@admin.register(AIPlan)
class AIPlanAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "price", "credits", "validity_days", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(AIActionCost)
class AIActionCostAdmin(admin.ModelAdmin):
    list_display = ("action", "credits", "updated_at")


@admin.register(AICreditBatch)
class AICreditBatchAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "plan_name", "credits_granted", "credits_remaining", "activated_at", "expires_at")
    search_fields = ("user__email", "plan_name")
    raw_id_fields = ("user", "plan", "payment")


@admin.register(AIUsage)
class AIUsageAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "action", "credits", "status", "model", "estimated_cost_usd", "created_at")
    list_filter = ("status", "action")
    search_fields = ("user__email", "target_label", "request_id")
    raw_id_fields = ("user",)
