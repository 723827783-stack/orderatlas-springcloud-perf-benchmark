package com.orderatlas.catalog.dto;

import java.util.List;

public record ProductPage(List<ProductView> items, long total, int page, int limit) {
}
