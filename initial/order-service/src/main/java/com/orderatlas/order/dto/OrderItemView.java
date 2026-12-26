package com.orderatlas.order.dto;

public record OrderItemView(
        long productId,
        String sku,
        String name,
        String category,
        int quantity,
        int unitPriceCents,
        int lineTotalCents) {
}
