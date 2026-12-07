"""Operator portal — /operator/"""
from django.urls import path

from . import operator_views

urlpatterns = [
    path("", operator_views.operator_portal_home, name="operator_portal_home"),
    path("login/", operator_views.operator_login, name="operator_login"),
    path("logout/", operator_views.operator_logout, name="operator_logout"),
    path("dashboard/", operator_views.operator_dashboard, name="operator_dashboard_view"),
    path("profile/", operator_views.operator_profile_edit, name="operator_profile_edit"),
    path("profile/edit/", operator_views.operator_profile_edit),
    path("bookings/", operator_views.operator_bookings, name="operator_bookings"),
    path("bookings/<int:pk>/complete/", operator_views.complete_booking, name="operator_complete_booking"),
    path("bookings/<int:pk>/cancel/", operator_views.host_cancel_booking, name="operator_cancel_booking"),
    path("listings/", operator_views.operator_storefronts, name="operator_storefronts"),
    path("storefront/<int:pk>/availability/", operator_views.add_block, name="operator_add_block"),
    path("storefront/<int:pk>/availability/<int:block_id>/remove/", operator_views.remove_block, name="operator_remove_block"),
    path("storefronts/", operator_views.operator_storefronts),
    path("storefront/<int:pk>/edit/", operator_views.edit_storefront, name="operator_edit_storefront"),
    path("storefront/<int:pk>/delete/", operator_views.delete_storefront, name="operator_delete_storefront"),
    path("storefront/<int:pk>/toggle/", operator_views.toggle_storefront_active, name="toggle_storefront_active"),
    path("earnings/", operator_views.operator_earnings, name="operator_earnings_view"),
    path("payouts/<str:reference>/", operator_views.payout_statement, name="operator_payout_statement"),
]
