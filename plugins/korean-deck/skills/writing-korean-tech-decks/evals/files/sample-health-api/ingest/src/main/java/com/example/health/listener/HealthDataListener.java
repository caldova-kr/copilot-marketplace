package com.example.health.listener;

import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

/** 수집 이벤트를 받아 저장한다. 저장 구현은 샘플에서 생략했다. */
@Component
class HealthDataListener {

    private static final Logger log = LoggerFactory.getLogger(HealthDataListener.class);

    @KafkaListener(topics = "health-data", groupId = "ingest")
    void onEvent(Map<String, Object> document) {
        // 같은 _id로 다시 오면 같은 문서에 병합한다.
        log.info("store _id={}", document.get("_id"));
    }
}
