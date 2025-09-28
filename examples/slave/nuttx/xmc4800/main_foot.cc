#include "kickcat/CoE/OD.h"
#include "kickcat/ESC/XMC4800.h"
#include "kickcat/EEPROM/XMC4800EEPROM.h"
#include "kickcat/Mailbox.h"
#include "kickcat/OS/Time.h"
#include "kickcat/PDO.h"
#include "kickcat/slave/Slave.h"

namespace foot
{
struct imu
{
    int16_t accelerometerX; // raw data
    int16_t accelerometerY;
    int16_t accelerometerZ;

    int16_t gyroscopeX; // raw data.
    int16_t gyroscopeY;
    int16_t gyroscopeZ;

    int16_t temperature; // Celsius degrees
} __attribute__((packed));

struct Input
{
    uint16_t watchdog_counter;

    imu footIMU;

    uint16_t force_sensor0;
    uint16_t force_sensor1;
    uint16_t force_sensor2;
    uint16_t force_sensor3;
    uint16_t force_sensor_Vref;

    uint16_t boardStatus;
} __attribute__((packed));

struct Output
{
    uint16_t watchdog_counter;
} __attribute__((packed));
} // namespace foot

int main(int, char *[])
{
    using namespace kickcat;

    printf("\n\n\n\n XMC hello foot : this is new version\n");

    XMC4800 esc;
    XMC4800EEPROM eeprom;
    PDO pdo(&esc);
    slave::Slave slave(&esc, &pdo);

    eeprom.init();

    // Wait a bit for EEPROM to be fully loaded
    usleep(100000); // 100ms

    uint16_t al_status;
    uint16_t al_control;
    esc.read(reg::AL_STATUS, &al_status, sizeof(al_status));
    esc.read(reg::AL_CONTROL, &al_control, sizeof(al_control));
    printf("al_status %x al_control %x  \n", al_status, al_control);

    foot::Input input_PDO;
    foot::Output output_PDO;

    mailbox::response::Mailbox mbx(&esc, 1024);
    auto dictionary = CoE::createOD();
    mbx.enableCoE(std::move(dictionary));

    // Configure mailbox normally
    printf("Configuring mailbox...\n");
    int32_t mbx_result = mbx.configure();
    printf("Mailbox configure result: %d\n", mbx_result);
    bool mbx_ok = mbx.isConfigOk();
    printf("Mailbox config OK: %s\n", mbx_ok ? "true" : "false");

    slave.setMailbox(&mbx);
    pdo.setInput(&input_PDO);
    pdo.setOutput(&output_PDO);

    slave.start();

    uint32_t loop_counter = 0;
    uint16_t last_al_control = 0x1; // Start with INIT state

    while (true)
    {
        eeprom.process();
        slave.routine();

        // Check for state changes every loop (fast response)
        uint16_t current_al_status, current_al_control;
        esc.read(reg::AL_STATUS, &current_al_status, sizeof(current_al_status));
        esc.read(reg::AL_CONTROL, &current_al_control, sizeof(current_al_control));

        // Respond immediately to state change requests
        if (current_al_control != current_al_status)
        {
            printf("IMMEDIATE: State change requested: CONTROL=0x%x, STATUS=0x%x\n", current_al_control,
                   current_al_status);

            // Acknowledge the state change immediately
            esc.write(reg::AL_STATUS, &current_al_control, sizeof(current_al_control));
            printf("IMMEDIATE: Acknowledged state change to 0x%x\n", current_al_control);
            last_al_control = current_al_control;
        }

        // Print state information periodically
        if (loop_counter % 10000 == 0)
        {
            printf("Slave state: %s, loop: %u\n", toString(slave.state()), loop_counter);
            printf("AL_STATUS: 0x%x, AL_CONTROL: 0x%x\n", current_al_status, current_al_control);
        }

        if (slave.state() == State::SAFE_OP)
        {
            if (output_PDO.watchdog_counter != 0x00)
            {
                slave.validateOutputData();
            }
        }

        loop_counter++;
    }
    return 0;
}