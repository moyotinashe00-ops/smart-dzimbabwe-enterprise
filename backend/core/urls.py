from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    SearchOperatorsView,
    OnboardOperatorView,
    GuestCheckoutView,
    SubmitReviewView,
    ModerateReviewView,
    InitiatePaynowPaymentView,
    paynow_webhook,
    PaynowPaymentStatusView,
    OperatorEarningsView,
    ProcessPayoutBatchView,
    TranscribeAudioView,
)
from . import views
from .views import (
    SearchOperatorsView,
    OnboardOperatorView,
    GuestCheckoutView,
    SubmitReviewView,
    ModerateReviewView,
)

router = DefaultRouter()
router.register("operators", views.OperatorViewSet)
router.register("storefronts", views.StorefrontViewSet)
router.register("bookings", views.BookingViewSet)
router.register("payments", views.PaymentViewSet)

urlpatterns = [
    path("mobile/v1/", include("core.mobile_urls")),
    path("search/", SearchOperatorsView.as_view(), name="api-search"),
    path("operators/onboard/", OnboardOperatorView.as_view(), name="api-onboard-operator"),
    path("bookings/checkout/", GuestCheckoutView.as_view(), name="api-guest-checkout"),
    path("reviews/submit/", SubmitReviewView.as_view(), name="api-submit-review"),
    path("reviews/moderate/", ModerateReviewView.as_view(), name="api-moderate-review"),
    path("dashboard-stats/", views.dashboard_stats, name="dashboard-stats"),
    path("payments/initiate/", InitiatePaynowPaymentView.as_view(), name="paynow-initiate"),
    path("payments/paynow-webhook/", paynow_webhook, name="paynow-webhook"),
    path("payments/<str:payment_reference>/status/", PaynowPaymentStatusView.as_view(), name="paynow-status"),
    path("operators/my-earnings/", OperatorEarningsView.as_view(), name="operator-earnings"),
    path("admin/payouts/process-batch/", ProcessPayoutBatchView.as_view(), name="payouts-process-batch"),
    path("transcribe-audio/", TranscribeAudioView.as_view(), name="transcribe-audio"),
    path("destinations/load/", views.DestinationLoadView.as_view(), name="destination-load"),
    path("splits/quote/", views.SplitQuoteView.as_view(), name="split-quote"),
    path("", include(router.urls)),
]
