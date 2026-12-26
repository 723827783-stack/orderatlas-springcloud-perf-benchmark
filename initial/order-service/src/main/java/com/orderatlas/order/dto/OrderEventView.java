package com.orderatlas.order.dto;

public record OrderEventView(long id, String type, String message, String createdAt) {
}
