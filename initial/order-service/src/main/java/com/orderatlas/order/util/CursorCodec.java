package com.orderatlas.order.util;

import com.orderatlas.order.web.ApiException;

import java.nio.charset.StandardCharsets;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.ResolverStyle;
import java.util.Base64;

/**
 * Opaque page token: url-safe base64 of {@code <createdAt>|<id>}.
 */
public final class CursorCodec {

    public record Position(LocalDateTime createdAt, long id) {
    }

    private static final DateTimeFormatter FMT = DateTimeFormatter
            .ofPattern("uuuu-MM-dd'T'HH:mm:ss")
            .withResolverStyle(ResolverStyle.STRICT);

    private CursorCodec() {
    }

    public static String encode(LocalDateTime createdAt, long id) {
        String raw = createdAt.format(FMT) + "|" + id;
        return Base64.getUrlEncoder().withoutPadding()
                .encodeToString(raw.getBytes(StandardCharsets.UTF_8));
    }

    public static Position decode(String token) {
        try {
            if (token == null || token.isBlank()) {
                throw new IllegalArgumentException("empty token");
            }
            String raw = new String(Base64.getUrlDecoder().decode(token), StandardCharsets.UTF_8);
            String[] parts = raw.split("\\|");
            if (parts.length != 2) {
                throw new IllegalArgumentException("bad token shape");
            }
            LocalDateTime createdAt = LocalDateTime.parse(parts[0], FMT);
            long id = Long.parseLong(parts[1]);
            if (id <= 0) {
                throw new IllegalArgumentException("bad id");
            }
            return new Position(createdAt, id);
        } catch (RuntimeException ex) {
            throw new ApiException(400, "invalid cursor");
        }
    }
}
