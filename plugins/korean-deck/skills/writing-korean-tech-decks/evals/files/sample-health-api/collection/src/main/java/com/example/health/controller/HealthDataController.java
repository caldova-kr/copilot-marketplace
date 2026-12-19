package com.example.health.controller;

import java.util.List;
import java.util.Map;
import java.util.Set;

import com.example.health.dto.HealthRecord;
import com.example.health.messaging.EventPublisher;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class HealthDataController {

    private static final Set<String> REGISTERED = Set.of("steps", "heart_rate", "sleep");

    private final EventPublisher eventPublisher;

    public HealthDataController(EventPublisher eventPublisher) {
        this.eventPublisher = eventPublisher;
    }

    @PostMapping("/v1/{collection}")
    public ResponseEntity<Map<String, Object>> upsert(@PathVariable String collection,
                                                      @RequestBody List<HealthRecord> records) {
        if (!REGISTERED.contains(collection)) {
            return ResponseEntity.unprocessableEntity().body(Map.of("error_code", 42200));
        }
        List<Map<String, Object>> documents = records.stream()
                .map(r -> Map.<String, Object>of("_id", r.deviceUuid() + "_" + r.dataUuid(), "values", r.values()))
                .toList();
        documents.forEach(document -> eventPublisher.publish(collection, document));
        // 200은 발행 성공이지 ingest의 저장 완료가 아니다.
        return ResponseEntity.ok(Map.of("ok", true));
    }
}
