package com.orderatlas.order.repo;

import com.orderatlas.order.domain.OrderEntity;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDateTime;
import java.util.List;

public interface OrderRepository extends JpaRepository<OrderEntity, Long>, JpaSpecificationExecutor<OrderEntity> {

    @Query("select o from OrderEntity o where o.createdAt >= :start and o.createdAt < :end "
            + "order by o.createdAt asc, o.id asc")
    List<OrderEntity> findInRange(@Param("start") LocalDateTime start, @Param("end") LocalDateTime end);
}
