from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from catalog.models import Cart

from .models import Order, OrderItem


class OrderItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = OrderItem
        fields = ["product", "product_title", "quantity", "price", "line_total"]
        read_only_fields = fields


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "status",
            "total",
            "shipping_address",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class OrderCreateSerializer(serializers.Serializer):
    cart_id = serializers.PrimaryKeyRelatedField(
        queryset=Cart.objects.all(),
        source="cart",
    )
    shipping_address = serializers.JSONField(required=False, allow_null=True)

    def validate_shipping_address(self, value):
        if value is not None and not isinstance(value, dict):
            raise serializers.ValidationError(
                "Provide the shipping address as an object."
            )
        return value

    @transaction.atomic
    def create(self, validated_data):
        cart = Cart.objects.select_for_update().get(
            pk=validated_data["cart"].pk,
        )
        cart_items = list(
            cart.items.select_for_update()
            .select_related("product")
            .order_by("pk")
        )
        if not cart_items:
            raise serializers.ValidationError(
                {"cart_id": "Cannot create an order from an empty cart."}
            )

        if any(not item.product.is_active for item in cart_items):
            raise serializers.ValidationError(
                {"cart_id": "The cart contains an unavailable product."}
            )

        order_items = [
            OrderItem(
                product=item.product,
                product_title=item.product.title,
                quantity=item.quantity,
                price=item.product.price,
            )
            for item in cart_items
        ]
        total = sum(
            (item.price * item.quantity for item in order_items),
            start=Decimal("0.00"),
        )
        order = Order.objects.create(
            user=validated_data["user"],
            total=total,
            shipping_address=validated_data.get("shipping_address"),
        )
        for item in order_items:
            item.order = order
        OrderItem.objects.bulk_create(order_items)
        cart.items.all().delete()
        return order
