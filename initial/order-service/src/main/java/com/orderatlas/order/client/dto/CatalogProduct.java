package com.orderatlas.order.client.dto;

public record CatalogProduct(
        long id,
        String sku,
        String name,
        String category,
        int unitPriceCents,
        int weightGrams,
        String status,
        String updatedAt) {
}
