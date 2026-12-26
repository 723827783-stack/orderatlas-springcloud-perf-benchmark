package com.orderatlas.catalog.seed;

import com.orderatlas.catalog.domain.Product;
import com.orderatlas.catalog.repo.ProductRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;

/**
 * Deterministic synthetic product master.
 *
 * <p>2400 products, 12 categories x 200.  Everything is generated from
 * {@link #SEED} with {@link java.util.Random}; no real data is involved.</p>
 *
 * <p>The seed defaults to {@code 20261226}.  Set the {@code ORDERATLAS_SEED}
 * environment variable before starting the stack to seed a different synthetic
 * catalogue (used by the verifier's fresh-seed phase).</p>
 */
@Component
public class CatalogSeeder implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(CatalogSeeder.class);

    /** Data seed; override at start-up with the ORDERATLAS_SEED environment variable. */
    public static final long SEED = seedFromEnv(20261226L);
    public static final int PRODUCTS_PER_CATEGORY = 200;
    public static final LocalDateTime DATA_START = LocalDateTime.of(2026, 8, 1, 0, 0, 0);
    public static final LocalDateTime DATA_END = LocalDateTime.of(2026, 12, 1, 0, 0, 0);

    public static final List<String> CATEGORIES = List.of(
            "apparel", "beauty", "books", "electronics", "grocery", "home",
            "office", "outdoor", "pets", "sports", "tools", "toys");

    private static final String[] ADJECTIVES = {
            "Aurora", "Brisk", "Cedar", "Dune", "Ember", "Fjord", "Grove", "Harbor", "Ivy", "Juniper",
            "Kite", "Lumen", "Meadow", "Nimbus", "Orchard", "Pebble", "Quartz", "Ripple", "Sable", "Tundra"
    };

    private static final Map<String, String[]> NOUNS = new HashMap<>();

    static {
        NOUNS.put("apparel", new String[]{"Cotton Tee", "Rain Jacket", "Wool Scarf", "Denim Apron"});
        NOUNS.put("beauty", new String[]{"Hand Cream", "Lip Balm", "Facial Cleanser", "Body Lotion"});
        NOUNS.put("books", new String[]{"Field Notebook", "Sketch Book", "Pocket Almanac", "Recipe Journal"});
        NOUNS.put("electronics", new String[]{"USB-C Hub", "Wireless Earbuds", "Mechanical Keyboard", "Power Bank"});
        NOUNS.put("grocery", new String[]{"Green Tea Tin", "Olive Oil Bottle", "Roasted Coffee", "Sea Salt Jar"});
        NOUNS.put("home", new String[]{"Ceramic Mug", "Linen Cushion", "Desk Lamp", "Wall Clock"});
        NOUNS.put("office", new String[]{"Gel Pen Set", "A5 Planner", "Document Tray", "Sticky Notes"});
        NOUNS.put("outdoor", new String[]{"Camp Stove", "Trail Bottle", "Trekking Poles", "Sleeping Pad"});
        NOUNS.put("pets", new String[]{"Rope Toy", "Ceramic Bowl", "Cat Tunnel", "Grooming Brush"});
        NOUNS.put("sports", new String[]{"Yoga Mat", "Jump Rope", "Resistance Band", "Water Bottle"});
        NOUNS.put("tools", new String[]{"Torque Wrench", "Tool Roll", "Utility Knife", "Tape Measure"});
        NOUNS.put("toys", new String[]{"Puzzle Cube", "Wooden Train", "Building Blocks", "Plush Bear"});
    }

    private final ProductRepository productRepository;

    public CatalogSeeder(ProductRepository productRepository) {
        this.productRepository = productRepository;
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
        if (productRepository.count() > 0) {
            return;
        }
        long started = System.currentTimeMillis();
        long windowSeconds = ChronoUnit.SECONDS.between(DATA_START, DATA_END);
        Random rng = new Random(SEED + 101);
        List<Product> products = new ArrayList<>(CATEGORIES.size() * PRODUCTS_PER_CATEGORY);
        long id = 1;
        for (String category : CATEGORIES) {
            String[] nouns = NOUNS.get(category);
            for (int i = 1; i <= PRODUCTS_PER_CATEGORY; i++) {
                Product p = new Product();
                p.setId(id);
                p.setSku(String.format("SKU-%04d", id));
                p.setName(ADJECTIVES[rng.nextInt(ADJECTIVES.length)] + " "
                        + nouns[rng.nextInt(nouns.length)] + " " + String.format("%03d", i));
                p.setCategory(category);
                p.setUnitPriceCents(499 + rng.nextInt(49_500));
                p.setWeightGrams(50 + rng.nextInt(19_950));
                p.setStatus(rng.nextInt(100) < 8 ? "DISCONTINUED" : "ACTIVE");
                p.setUpdatedAt(DATA_START.plusSeconds(rng.nextLong(windowSeconds)));
                products.add(p);
                id++;
            }
        }
        productRepository.saveAll(products);
        log.info("Seeded {} products across {} categories (seed={}) in {} ms",
                products.size(), CATEGORIES.size(), SEED, System.currentTimeMillis() - started);
    }
}
