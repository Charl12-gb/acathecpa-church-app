from django.urls import path

from .views import (
    ConfirmPaymentView,
    FeexPayWebhookView,
    InitiatePaymentView,
    MyPaymentsView,
    PaymentConfigView,
    PaymentDetailView,
)

urlpatterns = [
    path("", InitiatePaymentView.as_view(), name="initiate-payment"),
    path("config", PaymentConfigView.as_view(), name="payment-config"),
    path("me", MyPaymentsView.as_view(), name="my-payments"),
    path("webhook/feexpay", FeexPayWebhookView.as_view(), name="feexpay-webhook"),
    path("<int:payment_id>/confirm", ConfirmPaymentView.as_view(), name="confirm-payment"),
    path("<int:payment_id>", PaymentDetailView.as_view(), name="payment-detail"),
]
