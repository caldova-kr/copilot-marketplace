package com.example.health;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import com.example.health.controller.HealthDataController;
import com.example.health.messaging.EventPublisher;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

class HealthDataControllerTest {

    /** 발행 결과를 기록하는 테스트 대역. failure를 설정하면 발행이 실패한다. */
    static class RecordingPublisher implements EventPublisher {
        final List<Map<String, Object>> published = new ArrayList<>();
        RuntimeException failure;

        @Override
        public void publish(String collection, Map<String, Object> record) {
            if (failure != null) {
                throw failure;
            }
            published.add(record);
        }
    }

    private static final String BODY = """
            [{"deviceUuid": "d1", "dataUuid": "r1", "values": {"count": 120}}]""";

    @Test
    void unregisteredCollectionIsRejectedWithoutPublishing() throws Exception {
        RecordingPublisher publisher = new RecordingPublisher();
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new HealthDataController(publisher)).build();

        mvc.perform(post("/v1/unknown").contentType(MediaType.APPLICATION_JSON).content(BODY))
                .andExpect(status().isUnprocessableEntity());

        assertThat(publisher.published).isEmpty();
    }

    @Test
    void publishFailureFailsTheRequest() {
        RecordingPublisher publisher = new RecordingPublisher();
        publisher.failure = new IllegalStateException("publish failed");
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new HealthDataController(publisher)).build();

        assertThrows(Exception.class, () ->
                mvc.perform(post("/v1/steps").contentType(MediaType.APPLICATION_JSON).content(BODY)));

        assertThat(publisher.published).isEmpty();
    }
}
