package com.orderatlas.order.util;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;

public final class TimeFormat {

    private static final DateTimeFormatter FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss'Z'");

    private TimeFormat() {
    }

    public static String format(LocalDateTime value) {
        return value == null ? null : value.format(FMT);
    }
}
