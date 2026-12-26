package com.orderatlas.gateway;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * OrderAtlas API gateway.
 *
 * <p>Routes the public {@code /api/orders/**} and {@code /api/catalog/**} paths to the
 * corresponding Spring Cloud services. Service locations come from the static
 * "simple" discovery client (no Eureka / Consul needed to run the benchmark).</p>
 */
@SpringBootApplication
public class GatewayApplication {

    public static void main(String[] args) {
        SpringApplication.run(GatewayApplication.class, args);
    }
}
