package com.example.health.messaging;

import java.util.Map;

/** 수집한 레코드를 이벤트로 내보내는 계약. 구현은 app.events.mode로 고른다. */
public interface EventPublisher {

    void publish(String collection, Map<String, Object> record);
}
