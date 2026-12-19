package com.example.health.messaging;

import java.util.Map;

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

@Component
@ConditionalOnProperty(name = "app.events.mode", havingValue = "kafka")
class KafkaEventPublisher implements EventPublisher {

    private final KafkaTemplate<String, Object> kafka;

    KafkaEventPublisher(KafkaTemplate<String, Object> kafka) {
        this.kafka = kafka;
    }

    @Override
    public void publish(String collection, Map<String, Object> record) {
        // 전송 완료까지 기다려, 실패하면 호출한 요청도 실패하게 한다.
        kafka.send("health-data", collection, record).join();
    }
}
