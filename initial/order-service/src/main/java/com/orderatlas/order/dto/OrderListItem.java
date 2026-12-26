package com.orderatlas.order.dto;

import java.util.List;

public record OrderListItem(
        long id,
        String orderNo,
        String status,
        String priority,
        String warehouse,
        CustomerBrief customer,
        int itemCount,
        int totalCents,
        List<OrderItemView> items,
        String createdAt,
        String updatedAt) {
}
