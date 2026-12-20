from django.contrib import admin

from .models import Profile, PointRule, RecycleSession, RecycleTransaction


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "points")
    search_fields = ("user__username",)


@admin.register(RecycleTransaction)
class RecycleTransactionAdmin(admin.ModelAdmin):
    list_display = ("user", "material", "quantity", "points", "created_at")
    list_filter = ("material", "created_at")
    search_fields = ("user__username",)


@admin.register(RecycleSession)
class RecycleSessionAdmin(admin.ModelAdmin):
    list_display = ("token", "material", "quantity", "points", "claimed_by", "claimed_at", "expires_at")
    list_filter = ("material", "claimed_at")


@admin.register(PointRule)
class PointRuleAdmin(admin.ModelAdmin):
    list_display = ("material", "points_per_item")
    list_editable = ("points_per_item",)
