package com.orderatlas.order.client.dto;

import java.util.List;

public record CatalogProductPage(List<CatalogProduct> items, long total, int page, int limit) {
}
