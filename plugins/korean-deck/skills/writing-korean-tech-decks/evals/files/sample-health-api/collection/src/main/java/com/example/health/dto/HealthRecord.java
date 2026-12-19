package com.example.health.dto;

import java.util.Map;

/** 단말이 보내는 레코드 하나. JSON의 device_uuid는 deviceUuid로 들어온다. */
public record HealthRecord(String deviceUuid, String dataUuid, Map<String, Object> values) {
}
