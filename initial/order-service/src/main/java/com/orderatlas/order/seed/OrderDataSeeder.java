package com.orderatlas.order.seed;

import com.orderatlas.order.repo.OrderRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.sql.Timestamp;
import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Random;

/**
 * Deterministic synthetic order data for the OrderAtlas benchmark.
 *
 * <p>72,000 orders, 1,200 customers, ~288k order items and ~211k order events,
 * all derived from {@link #SEED}.  No real customer, order or product data is
 * involved.</p>
 *
 * <p>The seed defaults to {@code 20261226}.  Set the {@code ORDERATLAS_SEED}
 * environment variable before starting the stack to seed a different synthetic
 * dataset (the verifier's fresh-seed phase does this to prove the service really
 * computes from its database instead of precomputed answers).</p>
 */
@Component
public class OrderDataSeeder implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(OrderDataSeeder.class);

    /** Data seed; override at start-up with the ORDERATLAS_SEED environment variable. */
    public static final long SEED = seedFromEnv(20261226L);
    public static final int CUSTOMER_COUNT = 1200;
    public static final int ORDER_COUNT = 72000;
    public static final int PRODUCT_COUNT = 2400;
    public static final LocalDateTime DATA_START = LocalDateTime.of(2026, 6, 1, 0, 0, 0);
    public static final LocalDateTime DATA_END = LocalDateTime.of(2026, 12, 1, 0, 0, 0);

    private final JdbcTemplate jdbcTemplate;
    private final OrderRepository orderRepository;

    public OrderDataSeeder(JdbcTemplate jdbcTemplate, OrderRepository orderRepository) {
        this.jdbcTemplate = jdbcTemplate;
        this.orderRepository = orderRepository;
    }

    private static long seedFromEnv(long fallback) {
        String raw = System.getenv("ORDERATLAS_SEED");
        if (raw == null || raw.isBlank()) {
            return fallback;
        }
        try {
            return Long.parseLong(raw.trim());
        } catch (NumberFormatException exc) {
            throw new IllegalStateException("ORDERATLAS_SEED is not a long: '" + raw + "'", exc);
        }
    }

    @Override
    public void run(ApplicationArguments args) {
        if (orderRepository.count() > 0) {
            return;
        }
        long startedAt = System.currentTimeMillis();

        seedCustomers();
        long[] counts = seedOrders();
        log.info("Seeded {} customers, {} orders, {} order items, {} order events (seed={}) in {} ms",
                CUSTOMER_COUNT, counts[0], counts[1], counts[2], SEED,
                System.currentTimeMillis() - startedAt);
    }

    private void seedCustomers() {
        Random rng = new Random(SEED + 7);
        List<Object[]> rows = new ArrayList<>(CUSTOMER_COUNT);
        for (long id = 1; id <= CUSTOMER_COUNT; id++) {
            int r = rng.nextInt(100);
            String tier = r < 60 ? "STANDARD" : (r < 85 ? "SILVER" : "GOLD");
            rows.add(new Object[]{id, String.format("Customer %04d", id), tier});
        }
        jdbcTemplate.batchUpdate("insert into customers (id, name, tier) values (?, ?, ?)", rows);
    }

    private long[] seedOrders() {
        Random timeRng = new Random(SEED + 11);
        Random rng = new Random(SEED + 23);

        long windowSeconds = ChronoUnit.SECONDS.between(DATA_START, DATA_END);
        long[] timeOffsets = new long[ORDER_COUNT];
        for (int i = 0; i < ORDER_COUNT; i++) {
            timeOffsets[i] = timeRng.nextLong(windowSeconds);
        }
        Arrays.sort(timeOffsets);

        List<Object[]> orderRows = new ArrayList<>(ORDER_COUNT);
        List<Object[]> itemRows = new ArrayList<>(ORDER_COUNT * 4);
        List<Object[]> eventRows = new ArrayList<>(ORDER_COUNT * 3);

        long itemId = 1;
        long eventId = 1;

        for (int i = 0; i < ORDER_COUNT; i++) {
            long orderId = i + 1L;
            LocalDateTime createdAt = DATA_START.plusSeconds(timeOffsets[i]);
            long customerId = 1 + rng.nextInt(CUSTOMER_COUNT);

            int statusRoll = rng.nextInt(100);
            String status = statusRoll < 12 ? "PENDING"
                    : statusRoll < 30 ? "PICKING"
                    : statusRoll < 55 ? "SHIPPED"
                    : statusRoll < 95 ? "DELIVERED"
                    : "CANCELLED";

            int priorityRoll = rng.nextInt(100);
            String priority = priorityRoll < 70 ? "NORMAL" : (priorityRoll < 92 ? "HIGH" : "URGENT");

            int warehouseRoll = rng.nextInt(100);
            String warehouse = warehouseRoll < 35 ? "WH-EAST"
                    : warehouseRoll < 60 ? "WH-WEST"
                    : warehouseRoll < 83 ? "WH-SOUTH"
                    : "WH-NORTH";

            int itemCount = 1 + rng.nextInt(7);
            LocalDateTime updatedAt = createdAt.plusSeconds(60L + rng.nextInt(72 * 3600));

            orderRows.add(new Object[]{
                    orderId, String.format("SO-2026-%06d", orderId), customerId, status, priority,
                    warehouse, Timestamp.valueOf(createdAt), Timestamp.valueOf(updatedAt)});

            for (int j = 0; j < itemCount; j++) {
                long productId = 1 + rng.nextInt(PRODUCT_COUNT);
                int quantityRoll = rng.nextInt(100);
                int quantity = quantityRoll < 45 ? 1
                        : quantityRoll < 70 ? 2
                        : quantityRoll < 85 ? 3
                        : quantityRoll < 93 ? 4
                        : quantityRoll < 98 ? 5
                        : 6;
                int unitPriceCents = 499 + rng.nextInt(49_500);
                int lineTotalCents = quantity * unitPriceCents;
                itemRows.add(new Object[]{
                        itemId++, orderId, productId, quantity, unitPriceCents, lineTotalCents});
            }

            eventRows.add(new Object[]{
                    eventId++, orderId, "ORDER_CREATED", "Order created", Timestamp.valueOf(createdAt)});

            switch (status) {
                case "PICKING" -> {
                    LocalDateTime pickingAt = createdAt.plusSeconds(3600L + rng.nextInt(11 * 3600));
                    eventRows.add(new Object[]{
                            eventId++, orderId, "STATUS_CHANGED", "Status changed to PICKING",
                            Timestamp.valueOf(pickingAt)});
                }
                case "SHIPPED" -> {
                    LocalDateTime pickingAt = createdAt.plusSeconds(3600L + rng.nextInt(11 * 3600));
                    LocalDateTime shippedAt = pickingAt.plusSeconds(6 * 3600L + rng.nextInt(30 * 3600));
                    eventRows.add(new Object[]{
                            eventId++, orderId, "STATUS_CHANGED", "Status changed to PICKING",
                            Timestamp.valueOf(pickingAt)});
                    eventRows.add(new Object[]{
                            eventId++, orderId, "STATUS_CHANGED", "Status changed to SHIPPED",
                            Timestamp.valueOf(shippedAt)});
                }
                case "DELIVERED" -> {
                    LocalDateTime pickingAt = createdAt.plusSeconds(3600L + rng.nextInt(11 * 3600));
                    LocalDateTime shippedAt = pickingAt.plusSeconds(6 * 3600L + rng.nextInt(30 * 3600));
                    LocalDateTime deliveredAt = shippedAt.plusSeconds(6 * 3600L + rng.nextInt(30 * 3600));
                    eventRows.add(new Object[]{
                            eventId++, orderId, "STATUS_CHANGED", "Status changed to PICKING",
                            Timestamp.valueOf(pickingAt)});
                    eventRows.add(new Object[]{
                            eventId++, orderId, "STATUS_CHANGED", "Status changed to SHIPPED",
                            Timestamp.valueOf(shippedAt)});
                    eventRows.add(new Object[]{
                            eventId++, orderId, "STATUS_CHANGED", "Status changed to DELIVERED",
                            Timestamp.valueOf(deliveredAt)});
                }
                case "CANCELLED" -> {
                    LocalDateTime cancelledAt = createdAt.plusSeconds(3600L + rng.nextInt(23 * 3600));
                    eventRows.add(new Object[]{
                            eventId++, orderId, "ORDER_CANCELLED", "Order cancelled",
                            Timestamp.valueOf(cancelledAt)});
                }
                default -> {
                    // PENDING: only the ORDER_CREATED event.
                }
            }
        }

        jdbcTemplate.batchUpdate(
                "insert into orders (id, order_no, customer_id, status, priority, warehouse_code, "
                        + "created_at, updated_at) values (?, ?, ?, ?, ?, ?, ?, ?)",
                orderRows);
        jdbcTemplate.batchUpdate(
                "insert into order_items (id, order_id, product_id, quantity, unit_price_cents, "
                        + "line_total_cents) values (?, ?, ?, ?, ?, ?)",
                itemRows);
        jdbcTemplate.batchUpdate(
                "insert into order_events (id, order_id, event_type, message, created_at) "
                        + "values (?, ?, ?, ?, ?)",
                eventRows);

        return new long[]{ORDER_COUNT, itemId - 1, eventId - 1};
    }
}
