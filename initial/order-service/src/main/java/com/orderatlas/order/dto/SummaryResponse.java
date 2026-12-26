package com.orderatlas.order.dto;

import java.util.List;

public record SummaryResponse(
        String from,
        String to,
        long orderCount,
        long revenueCents,
        long units,
        List<StatusSummary> byStatus,
        List<WarehouseSummary> byWarehouse,
        List<CategorySummary> byCategory) {
}
