package com.orderatlas.catalog.dto;

import com.orderatlas.catalog.domain.Product;

import java.time.format.DateTimeFormatter;

public record ProductView(
        long id,
        String sku,
        String name,
        String category,
        int unitPriceCents,
        int weightGrams,
        String status,
        String updatedAt) {

    private static final DateTimeFormatter TS = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss'Z'");

    public static ProductView from(Product p) {
        return new ProductView(
                p.getId(), p.getSku(), p.getName(), p.getCategory(),
                p.getUnitPriceCents(), p.getWeightGrams(), p.getStatus(),
                p.getUpdatedAt().format(TS));
    }
}
