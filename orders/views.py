from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import GenericAPIView, ListCreateAPIView, RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Order
from .serializers import OrderCreateSerializer, OrderSerializer


class OrderListSet(ListCreateAPIView):
    permission_classes = {IsAuthenticated}

    def get_queryset(self):
        return (
            Order.objects.filter(user=self.request.user)
            .prefetch_related("items")
        )

    def get_serializer_class(self):
        if self.request.method == "POST":
            return OrderCreateSerializer
        return OrderSerializer

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save(user=request.user)
        response_data = OrderSerializer(
            order,
            context=self.get_serializer_context(),
        ).data
        return Response(response_data, status=status.HTTP_201_CREATED)


class OrderDetailView(RetrieveAPIView):
    serializer_class = OrderSerializer
    permission_classes = {IsAuthenticated}

    def get_queryset(self):
        return (
            Order.objects.filter(user=self.request.user)
            .prefetch_related("items")
        )


class OrderCancelView(GenericAPIView):
    serializer_class = OrderSerializer
    permission_classes = {IsAuthenticated}

    @transaction.atomic
    def post(self, request, **kwargs):
        order = get_object_or_404(
            Order.objects.filter(user=request.user).select_for_update(),
            pk=kwargs["pk"],
        )
        if order.status != Order.Status.PENDING:
            raise ValidationError(
                {"status": "Only pending orders can be cancelled."}
            )

        order.status = Order.Status.CANCELLED
        order.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(order).data)