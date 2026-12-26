package com.orderatlas.order.repo;

import com.orderatlas.order.domain.OrderEventEntity;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface OrderEventRepository extends JpaRepository<OrderEventEntity, Long> {

    List<OrderEventEntity> findByOrderIdOrderByCreatedAtAscIdAsc(Long orderId);
}
