package com.orderatlas.order.dto;

import java.util.List;

public record OrderListResponse(List<OrderListItem> items, long count, int limit, String nextCursor) {
}
