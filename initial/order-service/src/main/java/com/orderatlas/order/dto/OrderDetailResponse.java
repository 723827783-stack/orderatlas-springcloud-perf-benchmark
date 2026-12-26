package com.orderatlas.order.dto;

import java.util.List;

public record OrderDetailResponse(
        long id,
        String orderNo,
        String status,
        String priority,
        String warehouse,
        CustomerDetail customer,
        int itemCount,
        int totalCents,
        List<OrderItemView> items,
        List<OrderEventView> events,
        String createdAt,
        String updatedAt) {
}
