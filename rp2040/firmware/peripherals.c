#include "board.h"

#include <string.h>

#include "hardware/clocks.h"
#include "hardware/flash.h"
#include "hardware/i2c.h"
#include "hardware/pwm.h"
#include "hardware/uart.h"
#include "pico/flash.h"
#include "pico/stdlib.h"

static unsigned fan_slice;
static uint32_t saved_generation;
static int saved_slot = -1;
enum { CONFIG_BASE = PICO_FLASH_SIZE_BYTES - 2 * FLASH_SECTOR_SIZE, PWM_TOP = 999 };

void peripherals_init(void)
{
    gpio_pull_up(ENCODER_A);
    gpio_pull_up(ENCODER_B);
    gpio_pull_up(BUTTON);
    gpio_pull_down(PI_LIVE);
    uart_init(uart0, 115200);
    uart_set_format(uart0, 8, 1, UART_PARITY_NONE);
    gpio_set_function(PI_TX, GPIO_FUNC_UART);
    gpio_set_function(PI_RX, GPIO_FUNC_UART);
    gpio_pull_up(PI_RX);
    i2c_init(i2c1, PORTABLE_I2C_HZ);
    gpio_set_function(SDA, GPIO_FUNC_I2C);
    gpio_set_function(SCL, GPIO_FUNC_I2C);
    fan_slice = pwm_gpio_to_slice_num(FAN_PWM);
    pwm_config cfg = pwm_get_default_config();
    pwm_config_set_wrap(&cfg, PWM_TOP);
    pwm_config_set_clkdiv(&cfg, (float)clock_get_hz(clk_sys) / (PORTABLE_FAN_HZ * (PWM_TOP + 1)));
    pwm_init(fan_slice, &cfg, true);
    gpio_set_function(FAN_PWM, GPIO_FUNC_PWM);
    fan_pwm(100);
}

void fan_pwm(unsigned duty)
{
    pwm_set_gpio_level(FAN_PWM, duty * (PWM_TOP + 1) / 100);
}

bool oled_write(const uint8_t *bytes, size_t count)
{
    return i2c_write_timeout_us(i2c1, 0x3c, bytes, count, false, 3500) == (int)count;
}

bool serial_send(Serial *serial, const Message *msg)
{
    if (serial->tx_offset < serial->tx_size)
        return false;
    serial->tx_size = wire_encode(msg, (char *)serial->tx);
    serial->tx_offset = 0;
    return serial->tx_size != 0;
}

void serial_flush(Serial *serial)
{
    while (serial->tx_offset < serial->tx_size && uart_is_writable(uart0))
        uart_get_hw(uart0)->dr = serial->tx[serial->tx_offset++];
}

Battery battery_read(void)
{
#if PORTABLE_MAX17048
    uint8_t reg = 0x02, bytes[4];
    if (i2c_write_timeout_us(i2c1, 0x36, &reg, 1, true, 2500) != 1 ||
        i2c_read_timeout_us(i2c1, 0x36, bytes, 4, false, 2500) != 4)
        return (Battery){0};
    unsigned mv = ((bytes[0] << 8) | bytes[1]) * 5u / 64;
    unsigned soc = ((bytes[2] << 8) | bytes[3]) * 100u / 256;
    if (mv < 2000 || mv > 4600 || soc > 15000)
        return (Battery){0};
    return (Battery){mv, soc > 10000 ? 10000 : soc, true};
#else
    return (Battery){0};
#endif
}

static const uint8_t *flash_slot(int slot)
{
    return (const uint8_t *)(XIP_BASE + CONFIG_BASE + slot * FLASH_SECTOR_SIZE);
}

Settings flash_load(void)
{
    Settings result = defaults;
    for (int slot = 0; slot < 2; ++slot) {
        const uint8_t *page = flash_slot(slot);
        Settings candidate;
        if (memcmp(page, "POS1", 4) == 0 && wire_crc(page, 18) == get16(page + 18) &&
            settings_decode(&candidate, page + 8) &&
            (saved_slot < 0 || newer(get32(page + 4), saved_generation))) {
            saved_slot = slot;
            saved_generation = get32(page + 4);
            result = candidate;
        }
    }
    return result;
}

typedef struct { uint8_t page[FLASH_PAGE_SIZE]; uint32_t offset; } FlashWrite;

static void write_flash(void *parameter)
{
    FlashWrite *write = parameter;
    flash_range_erase(write->offset, FLASH_SECTOR_SIZE);
    flash_range_program(write->offset, write->page, sizeof(write->page));
}

bool flash_save(const Settings *settings)
{
    uint8_t bytes[CONFIG_SIZE];
    settings_encode(settings, bytes);
    if (saved_slot >= 0 && memcmp(flash_slot(saved_slot) + 8, bytes, sizeof(bytes)) == 0)
        return true;
    int slot = saved_slot == 0 ? 1 : 0;
    FlashWrite write = {.offset = CONFIG_BASE + slot * FLASH_SECTOR_SIZE};
    memcpy(write.page, "POS1", 4);
    put32(write.page + 4, saved_generation + 1);
    memcpy(write.page + 8, bytes, sizeof(bytes));
    put16(write.page + 18, wire_crc(write.page, 18));
    if (flash_safe_execute(write_flash, &write, 30) != PICO_OK ||
        memcmp(flash_slot(slot), write.page, sizeof(write.page)) != 0)
        return false;
    ++saved_generation;
    saved_slot = slot;
    return true;
}
