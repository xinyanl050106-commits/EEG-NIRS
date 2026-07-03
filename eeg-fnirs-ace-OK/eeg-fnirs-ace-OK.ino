// ==================== eeg-fnirs-ace-OK.ino (完整修改版) ====================
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <Adafruit_ADS1X15.h>
#include <SPI.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/queue.h>
#include <freertos/semphr.h>
#include <ArduinoJson.h>
#include <LSM6DSRSensor.h>
#include <esp_wifi.h>
#include <Preferences.h>  // NVS闪存 — 存储个性化基线

// ===== 修改点①：添加血氧计算头文件 =====
#include "fnirs_oxygen_srs.h"
// =======================================

// ==================== 设备配置 ====================
#define DEVICE_ID 3


// ==================== WiFi配置 ====================
const char* ssid = "ESP32_TEST";
const char* password = "12345678";

IPAddress pcIP(192, 168, 137, 1);
const int udpPort = 8888;

// ==================== 全局UDP对象 ====================
WiFiUDP udp;
WiFiUDP udpCmdListener;
#define CMD_UDP_PORT 8889

// ==================== 自定义帧格式定义 ====================
#define CMD_FRAME_HEADER    0xA5
#define CMD_FRAME_END       0x5A
#define ADDR_EEG_DATA       0x01

// ==================== 硬件引脚配置 ====================
#define LED_760NM_PIN       6
#define LED_850NM_PIN       7
#define BATTERY_ADC_PIN     4
#define STATUS_LED_RED      21
#define STATUS_LED_GREEN    14

// ==================== I2C配置 ====================
#define I2C_SDA 8
#define I2C_SCL 9

// ==================== ADS1299引脚配置 ====================
#define ADS1299_CS_PIN     10
#define ADS1299_DRDY_PIN   17
#define ADS1299_START_PIN  18
#define ADS1299_REST_PIN   19
#define ADS1299_PWDN_PIN   20

// ==================== SPI引脚配置 ====================
#define SPI_MOSI_PIN       11
#define SPI_MISO_PIN       13
#define SPI_SCLK_PIN       12

// ==================== ADS1299命令定义 ====================
#define ADS1299_WAKEUP     0x02
#define ADS1299_STANDBY    0x04
#define ADS1299_RESET      0x06
#define ADS1299_START      0x08
#define ADS1299_STOP       0x0A
#define ADS1299_RDATAC     0x10
#define ADS1299_SDATAC     0x11
#define ADS1299_RDATA      0x12
#define ADS1299_RREG       0x20
#define ADS1299_WREG       0x40

// ==================== ADS1299寄存器地址 ====================
#define ADS1299_REG_ID         0x00
#define ADS1299_REG_CONFIG1    0x01
#define ADS1299_REG_CONFIG2    0x02
#define ADS1299_REG_CONFIG3    0x03
#define ADS1299_REG_LOFF       0x04
#define ADS1299_REG_CH1SET     0x05
#define ADS1299_REG_CH2SET     0x06
#define ADS1299_REG_CH3SET     0x07
#define ADS1299_REG_CH4SET     0x08
#define ADS1299_REG_CH5SET     0x09
#define ADS1299_REG_CH6SET     0x0A
#define ADS1299_REG_CH7SET     0x0B
#define ADS1299_REG_CH8SET     0x0C
#define ADS1299_REG_RLDSENSP   0x0D
#define ADS1299_REG_RLDSENSN   0x0E
#define ADS1299_REG_LOFFSENSP  0x0F
#define ADS1299_REG_LOFFSENSN  0x10
#define ADS1299_REG_LOFFFLIP   0x11
#define ADS1299_REG_LOFFSTATP  0x12
#define ADS1299_REG_LOFFSTATN  0x13
#define ADS1299_REG_GPIO       0x14
#define ADS1299_REG_MISC1      0x15
#define ADS1299_REG_MISC2      0x16
#define ADS1299_REG_CONFIG4    0x17

// ==================== fNIRS时序配置 ====================
#define TARGET_CYCLE_TIME_MS   100
#define LED_SETTLE_TIME_MS     5
#define BETWEEN_MEASURE_DELAY  80

// ==================== 校准值 ====================
#define ADC_CH0_OFFSET      1100.0000f
#define ADC_CH1_OFFSET      1100.0000f
#define ADC_CH2_OFFSET      1100.0000f

// ===== 修改点②：血氧校准配置 =====
#define CALIBRATION_TIME_MS  10000    // 校准10秒（比值法不需要30秒）
#define CALIB_SAMPLE_MAX     100      // 校准采样数（10秒×10Hz）
// ==================================

// ==================== 电池电压阈值 ====================
#define BATTERY_LOW_THRESHOLD  1.0f

// ==================== 电压计算参数 ====================
#define ADC_MAX_VALUE       4095.0f
#define ADC_REF_VOLTAGE     3.3f
#define VOLTAGE_DIVIDER_RATIO 2.0f

// ==================== EEG配置参数 ====================
#define TARGET_SAMPLE_RATE 500
#define PACKET_RATE_HZ 20
#define SAMPLES_PER_PACKET 25
#define CHANNEL_COUNT 8
#define DATA_SIZE (SAMPLES_PER_PACKET * CHANNEL_COUNT * sizeof(float))

// ==================== 环形缓冲区配置 ====================
#define RING_BUFFER_SIZE 10

// ==================== 加速度计配置 ====================
const float ACCEL_SCALE_8G = 0.244140625f;
const int32_t ACCEL_OFFSET_X = -19;
const int32_t ACCEL_OFFSET_Y = -4;
const int32_t ACCEL_OFFSET_Z = -1013;

// ==================== UDP队列配置 ====================
#define UDP_QUEUE_SIZE 20

// ==================== 双核配置 ====================
#define STACK_SIZE 8192

// ==================== 数据结构 ====================
struct EEGPacketData {
    float data[SAMPLES_PER_PACKET][CHANNEL_COUNT];
    uint32_t packet_seq;
    bool valid;
};

struct AccelData {
    uint32_t timestamp;
    float x;
    float y;
    float z;
};

struct UDPTxTask {
    uint8_t* buffer;
    size_t length;
};

// ==================== 环形缓冲区 ====================
struct RingBuffer {
    EEGPacketData packets[RING_BUFFER_SIZE];
    volatile int write_index = 0;
    volatile int read_index = 0;
    SemaphoreHandle_t mutex;
    
    bool push(const EEGPacketData& packet) {
        if (xSemaphoreTake(mutex, portMAX_DELAY) == pdTRUE) {
            int next_write = (write_index + 1) % RING_BUFFER_SIZE;
            if (next_write != read_index) {
                packets[write_index] = packet;
                write_index = next_write;
                xSemaphoreGive(mutex);
                return true;
            }
            xSemaphoreGive(mutex);
            return false;
        }
        return false;
    }
    
    bool pop(EEGPacketData& packet) {
        if (xSemaphoreTake(mutex, portMAX_DELAY) == pdTRUE) {
            if (read_index != write_index) {
                packet = packets[read_index];
                read_index = (read_index + 1) % RING_BUFFER_SIZE;
                xSemaphoreGive(mutex);
                return true;
            }
            xSemaphoreGive(mutex);
            return false;
        }
        return false;
    }
    
    int available() {
        int avail;
        if (xSemaphoreTake(mutex, portMAX_DELAY) == pdTRUE) {
            avail = (write_index - read_index + RING_BUFFER_SIZE) % RING_BUFFER_SIZE;
            xSemaphoreGive(mutex);
            return avail;
        }
        return 0;
    }
};

// ==================== 全局变量 ====================
SPIClass *spi = nullptr;
Adafruit_ADS1115 ads;
LSM6DSRSensor *accel = nullptr;

volatile bool ads1299_initialized = false;
float pga = 12.0f;
unsigned long sample_count = 0;
unsigned long packet_count = 0;

float temp_buffer[SAMPLES_PER_PACKET][CHANNEL_COUNT];
int buffer_index = 0;

RingBuffer eegRingBuffer;

QueueHandle_t drdy_queue = NULL;
QueueHandle_t accel_queue = NULL;
QueueHandle_t udp_tx_queue = NULL;

enum SystemState {
    STATE_IDLE,
    STATE_760NM_LED_ON,
    STATE_760NM_READ,
    STATE_WAITING,
    STATE_850NM_LED_ON,
    STATE_850NM_READ
};

SystemState fnirsState = STATE_IDLE;
unsigned long fnirsStateStartTime = 0;
unsigned long fnirsNextCycleStart = 0;
uint32_t fnirsDataCounter = 0;
float n760_data = 0, f760_data = 0, n850_data = 0, f850_data = 0;

// ===== 修改点③：血氧计算相关全局变量 =====
fNIRSOxygenSRS oxygenCalc;            // SRS血氧计算引擎
BloodOxygenSRS latestOxygen;          // 最新血氧结果
bool oxygen_calibrated = false;       // 校准完成标志
bool calib_started = false;           // 校准是否已启动（区分"等待"和"进行中"）
float calib_sum_f760 = 0;             // 760nm基线累加
float calib_sum_f850 = 0;             // 850nm基线累加
int calib_count = 0;                  // 校准采样计数
unsigned long calib_start_time = 0;   // 校准开始时间
// ==========================================

uint8_t udp_buffer[9 + DATA_SIZE + 3 + 1];
AccelData latestAccel;

// ==================== CRC16计算 ====================
uint16_t crc16(const uint8_t* data, size_t len) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int j = 0; j < 8; j++) {
            if (crc & 1) {
                crc = (crc >> 1) ^ 0xA001;
            } else {
                crc >>= 1;
            }
        }
    }
    return crc;
}

// ==================== SPI传输函数 ====================
uint8_t spiTransfer(uint8_t data) { 
    return spi->transfer(data); 
}

void ADS1299_CS_LOW() { 
    digitalWrite(ADS1299_CS_PIN, LOW); 
    delayMicroseconds(1); 
}

void ADS1299_CS_HIGH() { 
    delayMicroseconds(1); 
    digitalWrite(ADS1299_CS_PIN, HIGH); 
}

// ==================== 发送命令 ====================
void ADS1299_Send_Cmd(uint8_t cmd) {
    ADS1299_CS_LOW();
    spiTransfer(cmd);
    ADS1299_CS_HIGH();
    delayMicroseconds(10);
}

// ==================== 读写寄存器 ====================
uint8_t readADS1299Register(uint8_t reg) {
    uint8_t value = 0;
    ADS1299_CS_LOW();
    spiTransfer(ADS1299_RREG | reg);
    spiTransfer(0x00);
    value = spiTransfer(0x00);
    ADS1299_CS_HIGH();
    delayMicroseconds(10);
    return value;
}

void writeADS1299Register(uint8_t reg, uint8_t value) {
    ADS1299_CS_LOW();
    spiTransfer(ADS1299_WREG | reg);
    spiTransfer(0x00);
    spiTransfer(value);
    ADS1299_CS_HIGH();
    delayMicroseconds(10);
}

// ==================== ADS1299上电复位 ====================
void ADS1299_Rest(void) {
    digitalWrite(ADS1299_CS_PIN, HIGH);
    digitalWrite(ADS1299_START_PIN, LOW);
    digitalWrite(ADS1299_REST_PIN, HIGH);
    digitalWrite(ADS1299_PWDN_PIN, HIGH);
    delay(200);
    
    digitalWrite(ADS1299_REST_PIN, LOW);
    delay(10);
    digitalWrite(ADS1299_REST_PIN, HIGH);
    delay(50);
    
    ADS1299_Send_Cmd(ADS1299_SDATAC);
    ADS1299_Send_Cmd(ADS1299_STOP);
}

// ==================== DRDY中断 ====================
void IRAM_ATTR ADS1299_DRDY_ISR() {
    BaseType_t xHigherPriorityTaskWoken = pdFALSE;
    uint32_t dummy = 0;
    xQueueSendFromISR(drdy_queue, &dummy, &xHigherPriorityTaskWoken);
    if (xHigherPriorityTaskWoken) {
        portYIELD_FROM_ISR();
    }
}

// ==================== 读取EEG数据 ====================
void ADS1299_ReadData(float *channels) {
    uint8_t rx_buf[27];
    
    ADS1299_CS_LOW();
    for (int i = 0; i < 27; i++) {
        rx_buf[i] = spiTransfer(0x00);
    }
    ADS1299_CS_HIGH();
    
    for(uint8_t ch = 0; ch < 8; ch++) {
        uint8_t index = 3 + 3 * ch;
        
        int32_t raw = (int32_t)((uint32_t)rx_buf[index] << 16 | 
                                (uint32_t)rx_buf[index+1] << 8 | 
                                (uint32_t)rx_buf[index+2]);
        
        if (raw & 0x800000) {
            raw |= 0xFF000000;
        }
        
        channels[ch] = (raw * 0.5364f) / pga;
    }
}

// ==================== 构建UDP数据包 ====================
uint16_t buildUDPPacket(uint32_t seq, uint8_t *data, uint16_t data_len, uint8_t *output) {
    int idx = 0;
    
    output[idx++] = CMD_FRAME_HEADER;
    output[idx++] = 1 + 4 + 1 + data_len + 2 + 1;
    output[idx++] = ADDR_EEG_DATA;
    
    output[idx++] = seq & 0xFF;
    output[idx++] = (seq >> 8) & 0xFF;
    output[idx++] = (seq >> 16) & 0xFF;
    output[idx++] = (seq >> 24) & 0xFF;
    
    output[7] = output[1] ^ output[2];
    
    output[8] = DEVICE_ID;
    
    memcpy(output + 9, data, data_len);
    idx = 9 + data_len;
    
    uint16_t crc = crc16(data, data_len);
    output[idx++] = crc & 0xFF;
    output[idx++] = (crc >> 8) & 0xFF;
    
    output[idx++] = CMD_FRAME_END;
    
    return idx;
}

// ==================== 异步发送EEG包 ====================
void sendEEGPacketAsync(EEGPacketData& packet) {
    uint16_t total_len = buildUDPPacket(packet.packet_seq,
                                       (uint8_t*)packet.data,
                                       DATA_SIZE,
                                       udp_buffer);
    
    uint8_t* buffer = (uint8_t*)malloc(total_len);
    if (buffer) {
        memcpy(buffer, udp_buffer, total_len);
        UDPTxTask task = {buffer, total_len};
        xQueueSend(udp_tx_queue, &task, 0);
    }
}

// ===== 修改点④：在fNIRS组合包中添加血氧字段 =====
void sendCombinedPacketAsync(uint32_t timestamp, uint32_t sample_id) {
    StaticJsonDocument<768> doc;  // 含血氧校准状态字段，需要更大缓冲区
    
    doc["device_id"] = DEVICE_ID;
    doc["type"] = "sensor";
    doc["t"] = timestamp;
    doc["id"] = sample_id;
    
    JsonObject fnirsObj = doc.createNestedObject("fnirs");
    fnirsObj["n760"] = n760_data;
    fnirsObj["f760"] = f760_data;
    fnirsObj["n850"] = n850_data;
    fnirsObj["f850"] = f850_data;
    
    // === 血氧校准状态（始终发送）===
    JsonObject oxyObj = doc.createNestedObject("oxygen");
    if (oxygen_calibrated && latestOxygen.valid) {
        // 校准完成 — 发送血氧数据
        oxyObj["rSO2"] = round(latestOxygen.rSO2 * 10) / 10.0f;
        oxyObj["delta_hbo"] = round(latestOxygen.delta_hbo * 100) / 100.0f;
        oxyObj["delta_hbr"] = round(latestOxygen.delta_hbr * 100) / 100.0f;
        oxyObj["delta_hbt"] = round(latestOxygen.delta_hbt * 100) / 100.0f;
        oxyObj["calibrated"] = true;
        oxyObj["calib_type"] = oxygenCalc.isPreStored() ? "loaded" : "fresh";
    } else if (calib_started) {
        // 校准进行中 — 发送进度
        oxyObj["calibrated"] = false;
        oxyObj["calib_progress"] = (int)((float)calib_count / CALIB_SAMPLE_MAX * 100);
        oxyObj["calib_type"] = "calibrating";
    } else {
        // 等待用户触发基线测量
        oxyObj["calibrated"] = false;
        oxyObj["calib_progress"] = 0;
        oxyObj["calib_type"] = "waiting";
    }
    // =============================
    
    if (xQueuePeek(accel_queue, &latestAccel, 0) == pdTRUE) {
        JsonObject accelObj = doc.createNestedObject("accel");
        accelObj["x"] = latestAccel.x;
        accelObj["y"] = latestAccel.y;
        accelObj["z"] = latestAccel.z;
        accelObj["t"] = latestAccel.timestamp;
    }
    
    String jsonString;
    serializeJson(doc, jsonString);
    
    uint8_t* buffer = (uint8_t*)malloc(jsonString.length() + 1);
    if (buffer) {
        memcpy(buffer, jsonString.c_str(), jsonString.length() + 1);
        UDPTxTask task = {buffer, jsonString.length()};
        xQueueSend(udp_tx_queue, &task, 0);
    }
}
// =================================================

// ==================== ADS1299初始化 ====================
void ADS1299_Init(void) {
    pinMode(ADS1299_CS_PIN, OUTPUT);
    pinMode(ADS1299_DRDY_PIN, INPUT_PULLUP);
    pinMode(ADS1299_START_PIN, OUTPUT);
    pinMode(ADS1299_REST_PIN, OUTPUT);
    pinMode(ADS1299_PWDN_PIN, OUTPUT);
    
    digitalWrite(ADS1299_CS_PIN, HIGH);
    digitalWrite(ADS1299_START_PIN, LOW);
    digitalWrite(ADS1299_REST_PIN, HIGH);
    digitalWrite(ADS1299_PWDN_PIN, HIGH);
    
    spi = new SPIClass(FSPI);
    spi->begin(SPI_SCLK_PIN, SPI_MISO_PIN, SPI_MOSI_PIN, ADS1299_CS_PIN);
    spi->setDataMode(SPI_MODE1);
    spi->setBitOrder(MSBFIRST);
    spi->setFrequency(4000000);
    
    ADS1299_Rest();
    
    uint8_t id_reg = readADS1299Register(ADS1299_REG_ID) & 0x1F;
    
    if (id_reg != 0x1E) {
        return;
    }
    
    writeADS1299Register(ADS1299_REG_CONFIG1, 0x95);
    writeADS1299Register(ADS1299_REG_CONFIG2, 0xC0);
    writeADS1299Register(ADS1299_REG_CONFIG3, 0xEC);
    writeADS1299Register(ADS1299_REG_LOFF, 0x00);
    
    for(int ch = 0; ch < 8; ch++) {
        writeADS1299Register(ADS1299_REG_CH1SET + ch, 0x50);
    }
    
    writeADS1299Register(ADS1299_REG_MISC1, 0x20);
    
    ADS1299_Send_Cmd(ADS1299_RDATAC);
    delay(1);
    
    digitalWrite(ADS1299_START_PIN, HIGH);
    digitalWrite(ADS1299_CS_PIN, LOW);
    
    ads1299_initialized = true;
}

// ==================== 电池电压读取 ====================
float readBatteryVoltage() {
    int adcValue = analogRead(BATTERY_ADC_PIN);
    float pinVoltage = ADC_REF_VOLTAGE * adcValue / ADC_MAX_VALUE;
    float batteryVoltage = pinVoltage * VOLTAGE_DIVIDER_RATIO;
    return batteryVoltage;
}

// ==================== 更新电源指示灯 ====================
void updateBatteryStatus() {
    float batteryVoltage = readBatteryVoltage();
    
    if (batteryVoltage > BATTERY_LOW_THRESHOLD) {
        digitalWrite(STATUS_LED_GREEN, HIGH);
        digitalWrite(STATUS_LED_RED, LOW);
    } else {
        digitalWrite(STATUS_LED_GREEN, LOW);
        digitalWrite(STATUS_LED_RED, HIGH);
    }
}

// ==================== fNIRS函数 ====================
float readAdcChannel(uint8_t channel, float offset) {
    int16_t rawValue = ads.readADC_SingleEnded(channel);
    return (rawValue * 0.125f) - offset;
}

// ==================== 加速度计初始化 ====================
void Accel_Init() {
    Wire.begin(I2C_SDA, I2C_SCL);
    accel = new LSM6DSRSensor(&Wire, LSM6DSR_I2C_ADD_L);
    
    if (accel->begin() == 0) {
        accel->Enable_X();
        accel->Disable_G();
        accel->Set_X_ODR(10.0f);
        accel->Set_X_FS(8);
    }
}

// ==================== 读取加速度计 ====================
bool Accel_Read(float &x, float &y, float &z) {
    if (!accel) return false;
    
    int32_t raw[3];
    if (accel->Get_X_Axes(raw) == LSM6DSR_OK) {
        x = (raw[0] + ACCEL_OFFSET_X) * ACCEL_SCALE_8G;
        y = (raw[1] + ACCEL_OFFSET_Y) * ACCEL_SCALE_8G;
        z = (raw[2] + ACCEL_OFFSET_Z) * ACCEL_SCALE_8G + 1000;
        
        x = round(x * 10) / 10;
        y = round(y * 10) / 10;
        z = round(z * 10) / 10;
        
        return true;
    }
    return false;
}

// ==================== 配置WiFi省电模式 ====================
void configWiFiPowerSave() {
    esp_wifi_set_ps(WIFI_PS_NONE);
}

// ==================== 连接WiFi ====================
void connectWiFi() {
    WiFi.begin(ssid, password);
    
    int attempts = 0;
    while (WiFi.status() != WL_CONNECTED && attempts < 30) {
        delay(500);
        attempts++;
    }
    
    if (WiFi.status() == WL_CONNECTED) {
        configWiFiPowerSave();
        udp.begin(udpPort);
    }
}

// ==================== UDP发送任务 ====================
void udp_sender_task(void *parameter) {
    UDPTxTask task;
    
    while(1) {
        if (xQueueReceive(udp_tx_queue, &task, pdMS_TO_TICKS(10)) == pdTRUE) {
            udp.beginPacket(pcIP, udpPort);
            udp.write(task.buffer, task.length);
            udp.endPacket();
            free(task.buffer);
        }
    }
}

// ==================== Core 0: EEG采集任务 ====================
void eeg_acquisition_task(void *parameter) {
    float channels[8];
    uint32_t dummy;
    
    while(1) {
        if (xQueueReceive(drdy_queue, &dummy, pdMS_TO_TICKS(10)) == pdTRUE) {
            ADS1299_ReadData(channels);
            sample_count++;
            
            for (int ch = 0; ch < CHANNEL_COUNT; ch++) {
                temp_buffer[buffer_index][ch] = channels[ch];
            }
            buffer_index++;
            
            if (buffer_index >= SAMPLES_PER_PACKET) {
                EEGPacketData packet;
                packet.packet_seq = packet_count;
                packet.valid = true;
                memcpy(packet.data, temp_buffer, sizeof(temp_buffer));
                
                eegRingBuffer.push(packet);
                
                packet_count++;
                buffer_index = 0;
            }
        }
    }
}

// ===== 修改点⑤：fNIRS采集任务中添加校准和血氧计算 =====
void fnirs_acquisition_task(void *parameter) {
    bool udp_queued = false;
    bool accel_read_in_cycle = false;
    static int diag_cycle = 0;  // 诊断计数器

    // 初始化校准时间
    calib_start_time = millis();

    while(1) {
        unsigned long now = millis();

        switch (fnirsState) {
            case STATE_IDLE:
                if (now >= fnirsNextCycleStart) {
                    fnirsDataCounter++;
                    fnirsState = STATE_760NM_LED_ON;
                    fnirsStateStartTime = now;
                    digitalWrite(LED_760NM_PIN, HIGH);
                    udp_queued = false;
                    accel_read_in_cycle = false;

                    // 每秒(10周期)输出一次GPIO+ADC诊断
                    diag_cycle++;
                    if (diag_cycle % 10 == 0) {
                        int g6 = digitalRead(LED_760NM_PIN);
                        int g7 = digitalRead(LED_850NM_PIN);
                        Serial.printf("[LED] cyc=%d G6=%d G7=%d "
                                      "n760=%.1f f760=%.1f n850=%.1f f850=%.1f calib=%d/%d\n",
                                      diag_cycle, g6, g7,
                                      n760_data, f760_data, n850_data, f850_data,
                                      calib_count, CALIB_SAMPLE_MAX);
                    }
                }
                break;
                
            case STATE_760NM_LED_ON:
                if (!accel_read_in_cycle && (now - fnirsStateStartTime >= 2)) {
                    AccelData accel_data;
                    accel_data.timestamp = now;
                    if (Accel_Read(accel_data.x, accel_data.y, accel_data.z)) {
                        xQueueOverwrite(accel_queue, &accel_data);
                    }
                    accel_read_in_cycle = true;
                }
                
                if (now - fnirsStateStartTime >= LED_SETTLE_TIME_MS) {
                    fnirsState = STATE_760NM_READ;
                }
                break;
                
            case STATE_760NM_READ:
                n760_data = readAdcChannel(1, ADC_CH1_OFFSET);
                delayMicroseconds(200);
                f760_data = readAdcChannel(0, ADC_CH0_OFFSET);
                digitalWrite(LED_760NM_PIN, LOW);
                
                // === 校准阶段：累加760nm数据 ===
                if (!oxygen_calibrated && calib_count < CALIB_SAMPLE_MAX) {
                    calib_sum_f760 += f760_data;
                }
                // ================================
                
                fnirsState = STATE_WAITING;
                fnirsStateStartTime = now;
                break;
                
            case STATE_WAITING:
                if (!udp_queued && (now - fnirsStateStartTime >= 10)) {
                    EEGPacketData packet;
                    int eeg_sent_count = 0;
                    while (eeg_sent_count < 2 && eegRingBuffer.pop(packet)) {
                        sendEEGPacketAsync(packet);
                        eeg_sent_count++;
                    }
                    
                    sendCombinedPacketAsync(now, fnirsDataCounter);
                    udp_queued = true;
                }
                
                if (now - fnirsStateStartTime >= BETWEEN_MEASURE_DELAY) {
                    fnirsState = STATE_850NM_LED_ON;
                    digitalWrite(LED_850NM_PIN, HIGH);
                    fnirsStateStartTime = now;
                }
                break;
                
            case STATE_850NM_LED_ON:
                if (now - fnirsStateStartTime >= LED_SETTLE_TIME_MS) {
                    fnirsState = STATE_850NM_READ;
                }
                break;
                
            case STATE_850NM_READ:
                n850_data = readAdcChannel(1, ADC_CH2_OFFSET);
                delayMicroseconds(200);
                f850_data = readAdcChannel(0, ADC_CH0_OFFSET);
                digitalWrite(LED_850NM_PIN, LOW);
                
                // === 校准阶段：累加850nm数据并检查是否完成 ===
                if (!oxygen_calibrated && calib_count < CALIB_SAMPLE_MAX) {
                    calib_sum_f850 += f850_data;
                    calib_count++;
                    
                    // 检查是否采集到足够样本
                    if (calib_count >= CALIB_SAMPLE_MAX) {
                        float baseline_f760 = calib_sum_f760 / CALIB_SAMPLE_MAX;
                        float baseline_f850 = calib_sum_f850 / CALIB_SAMPLE_MAX;
                        oxygenCalc.setBaseline(baseline_f760, baseline_f850);
                        oxygen_calibrated = true;

                        // ===== 保存基线到NVS闪存 =====
                        Preferences prefs;
                        prefs.begin("fnirs_base", false);
                        prefs.putFloat("base_f760", baseline_f760);
                        prefs.putFloat("base_f850", baseline_f850);
                        prefs.putBool("saved", true);
                        prefs.end();
                        // ============================

                        // 串口输出校准信息（调试用）
                        Serial.println("=== Oxygen Calibration Complete ===");
                        Serial.printf("  Baseline f760: %.2f\n", baseline_f760);
                        Serial.printf("  Baseline f850: %.2f\n", baseline_f850);
                        Serial.printf("  Samples: %d (saved to flash)\n", calib_count);
                        Serial.println("==================================");
                    }
                }
                // ========================================
                
                // === 实时血氧计算（校准完成后执行） ===
                if (oxygen_calibrated) {
                    latestOxygen = oxygenCalc.compute(
                        n760_data, f760_data, 
                        n850_data, f850_data
                    );
                }
                // ====================================
                
                fnirsNextCycleStart += TARGET_CYCLE_TIME_MS;
                if (fnirsNextCycleStart < millis()) fnirsNextCycleStart = millis();
                fnirsState = STATE_IDLE;
                break;
        }
        
        vTaskDelay(pdMS_TO_TICKS(1));
    }
}
// ====================================================

// ==================== LED 诊断测试 ====================
void testLEDs() {
    Serial.println("\n========== LED Diagnostic Test ==========");
    Serial.println("Testing GPIO6 (760nm LED) — should blink 3 times");

    for (int i = 0; i < 3; i++) {
        digitalWrite(LED_760NM_PIN, HIGH);
        Serial.printf("  GPIO6=HIGH (readback=%d)\n", digitalRead(LED_760NM_PIN));
        delay(400);
        digitalWrite(LED_760NM_PIN, LOW);
        Serial.printf("  GPIO6=LOW  (readback=%d)\n", digitalRead(LED_760NM_PIN));
        delay(400);
    }

    Serial.println("Testing GPIO7 (850nm LED) — should blink 3 times");

    for (int i = 0; i < 3; i++) {
        digitalWrite(LED_850NM_PIN, HIGH);
        Serial.printf("  GPIO7=HIGH (readback=%d)\n", digitalRead(LED_850NM_PIN));
        delay(400);
        digitalWrite(LED_850NM_PIN, LOW);
        Serial.printf("  GPIO7=LOW  (readback=%d)\n", digitalRead(LED_850NM_PIN));
        delay(400);
    }

    Serial.println("========== LED Test Complete ==========");
    Serial.println("If LEDs did NOT blink, check with multimeter:");
    Serial.println("  1. GPIO6/7 voltage vs GND (should be ~3.3V when HIGH)");
    Serial.println("  2. LED anode voltage vs GND");
    Serial.println("  3. LED polarity & current-limiting resistor");
    Serial.println("  4. On some ESP32-S3 boards GPIO6 may be used for flash");
    Serial.println("========================================\n");
}

// ==================== UDP命令处理 ====================
// 接收来自上位机的控制指令（如重新校准）
void processUdpCommands() {
    int packetSize = udpCmdListener.parsePacket();
    if (packetSize <= 0) return;

    char buf[256];
    int len = (packetSize < 255) ? packetSize : 255;
    udpCmdListener.read(buf, len);
    buf[len] = 0;

    StaticJsonDocument<200> doc;
    DeserializationError err = deserializeJson(doc, buf);
    if (err) {
        Serial.printf("[CMD] JSON parse error: %s\n", err.c_str());
        return;
    }

    const char* cmd = doc["cmd"];
    if (cmd == nullptr) return;

    // ── recalibrate: 重置基线校准 ──
    if (strcmp(cmd, "recalibrate") == 0) {
        calib_started = true;        // 标记校准已启动
        calib_count = 0;
        calib_sum_f760 = 0;
        calib_sum_f850 = 0;
        oxygen_calibrated = false;
        calib_start_time = millis();
        oxygenCalc.reset();  // 清除旧基线

        // 发送确认
        udpCmdListener.beginPacket(udpCmdListener.remoteIP(), udpCmdListener.remotePort());
        udpCmdListener.print("{\"status\":\"ok\",\"msg\":\"recalibrating\",\"calib_samples\":" + String(CALIB_SAMPLE_MAX) + "}");
        udpCmdListener.endPacket();

        Serial.println("=== 收到重新校准指令 ===");
        Serial.println("  旧基线已清除，开始10秒新鲜校准...");
        Serial.println("  请保持头部稳定、正常呼吸...");
    }
}

// ==================== setup ====================
void setup() {
    Serial.begin(115200);
    delay(500);  // 等待串口稳定

    pinMode(LED_760NM_PIN, OUTPUT);
    pinMode(LED_850NM_PIN, OUTPUT);
    pinMode(STATUS_LED_RED, OUTPUT);
    pinMode(STATUS_LED_GREEN, OUTPUT);

    digitalWrite(LED_760NM_PIN, LOW);
    digitalWrite(LED_850NM_PIN, LOW);
    digitalWrite(STATUS_LED_RED, LOW);
    digitalWrite(STATUS_LED_GREEN, LOW);

    // ---- LED 硬件诊断（最先执行，方便观察） ----
    testLEDs();
    // -------------------------------------------

    Wire.begin();
    if (ads.begin(0x49)) {
        ads.setGain(GAIN_ONE);
        ads.setDataRate(RATE_ADS1115_860SPS);
    }

    Accel_Init();
    ADS1299_Init();
    
    drdy_queue = xQueueCreate(10, sizeof(uint32_t));
    accel_queue = xQueueCreate(1, sizeof(AccelData));
    udp_tx_queue = xQueueCreate(UDP_QUEUE_SIZE, sizeof(UDPTxTask));
    eegRingBuffer.mutex = xSemaphoreCreateMutex();
    
    if (ads1299_initialized) {
        attachInterrupt(digitalPinToInterrupt(ADS1299_DRDY_PIN), ADS1299_DRDY_ISR, FALLING);
    }
    
    fnirsNextCycleStart = millis();
    updateBatteryStatus();
    connectWiFi();

    // 启动命令监听端口
    udpCmdListener.begin(CMD_UDP_PORT);
    Serial.printf("命令监听端口: %d (发送 recalibrate 指令到此端口)\n", CMD_UDP_PORT);
    Serial.printf("ESP32 IP: %s\n", WiFi.localIP().toString().c_str());

    // ===== 启动时不自动校准，等待上位机发送 recalibrate 指令 =====
    // 用户需先将设备贴于额头，再通过上位机点击「开始基线测量」
    oxygen_calibrated = false;
    calib_count = 0;
    calib_sum_f760 = 0;
    calib_sum_f850 = 0;
    Serial.println("=== 等待上位机发送 recalibrate 指令开始基线测量 ===");
    Serial.println("请在上位机中点击「开始基线测量」按钮");
    // ==========================================================

    Serial.println("=== EEG+fNIRS System Starting ===");
    
    xTaskCreatePinnedToCore(eeg_acquisition_task, "EEG", STACK_SIZE, NULL, 2, NULL, 0);
    xTaskCreatePinnedToCore(fnirs_acquisition_task, "fNIRS", STACK_SIZE, NULL, 3, NULL, 1);
    xTaskCreatePinnedToCore(udp_sender_task, "UDP_Sender", STACK_SIZE, NULL, 1, NULL, 1);
}

// ==================== loop ====================
void loop() {
    static unsigned long last_battery_check = 0;
    unsigned long now = millis();
    
    if (now - last_battery_check >= 10000) {
        last_battery_check = now;
        updateBatteryStatus();
    }
    
    // 检查UDP命令
    processUdpCommands();

    // 每5秒输出一次血氧值（调试用）
    static unsigned long last_oxygen_print = 0;
    if (oxygen_calibrated && latestOxygen.valid && (now - last_oxygen_print >= 5000)) {
        last_oxygen_print = now;
        Serial.printf("rSO2: %.1f%% | ΔHbO: %.2f | ΔHbR: %.2f | ΔHbT: %.2f\n",
                     latestOxygen.rSO2,
                     latestOxygen.delta_hbo,
                     latestOxygen.delta_hbr,
                     latestOxygen.delta_hbt);
    }
    
    vTaskDelay(pdMS_TO_TICKS(100));
}