"""Routes for the phone apps: /api/mobile/v1/… (see core/mobile_api.py)."""
from django.urls import path

from . import mobile_api as m

urlpatterns = [
    # Guests (no account)
    path("experiences/", m.ExperienceList.as_view(), name="m-experiences"),
    path("experiences/<int:pk>/", m.ExperienceDetail.as_view(), name="m-experience"),
    path("categories/", m.Categories.as_view(), name="m-categories"),
    path("bookings/", m.CreateBooking.as_view(), name="m-booking-create"),
    path("bookings/<str:reference>/", m.GuestBooking.as_view(), name="m-booking"),
    path("bookings/<str:reference>/pay/", m.PayBooking.as_view(), name="m-booking-pay"),
    path("bookings/<str:reference>/cancel/", m.CancelBooking.as_view(), name="m-booking-cancel"),
    path("bookings/<str:reference>/review/", m.ReviewBooking.as_view(), name="m-booking-review"),
    # Accounts
    path("auth/login/", m.Login.as_view(), name="m-login"),
    path("auth/logout/", m.Logout.as_view(), name="m-logout"),
    path("auth/register/", m.Register.as_view(), name="m-register"),
    # Hosts
    path("host/me/", m.HostMe.as_view(), name="m-host-me"),
    path("host/listings/", m.HostListings.as_view(), name="m-host-listings"),
    path("host/listings/<int:pk>/", m.HostListingDetail.as_view(), name="m-host-listing"),
    path("host/listings/<int:pk>/photos/", m.HostListingPhotos.as_view(), name="m-host-listing-photos"),
    path("host/bookings/", m.HostBookings.as_view(), name="m-host-bookings"),
    path("host/bookings/<int:pk>/complete/", m.HostCompleteBooking.as_view(), name="m-host-booking-complete"),
    path("host/earnings/", m.HostEarnings.as_view(), name="m-host-earnings"),
    # Platform staff
    path("staff/overview/", m.StaffOverview.as_view(), name="m-staff-overview"),
    path("staff/listings/", m.StaffListings.as_view(), name="m-staff-listings"),
    path("staff/listings/<int:pk>/action/", m.StaffListingAction.as_view(), name="m-staff-listing-action"),
    path("staff/operators/", m.StaffOperators.as_view(), name="m-staff-operators"),
    path("staff/operators/<int:pk>/pause/", m.StaffOperatorPause.as_view(), name="m-staff-operator-pause"),
]
