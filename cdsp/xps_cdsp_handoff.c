// SPDX-License-Identifier: GPL-2.0-only
// One-shot early boot workaround for the Dell XPS 13 9345, X1E80100.
// The CDSP can set RESTART_DONE before Linux installs its SMP2P IRQ.
// Ask the *existing* threaded handler to process the pending announcement.
// Never write firmware state or force a reset, ready flag or attachment.
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/of_platform.h>
#include <linux/interrupt.h>
#include <linux/io.h>
#include <linux/delay.h>
#include <linux/soc/qcom/smem.h>

#define CDSP_PID 5
#define INBOUND 94
#define OUTBOUND 432
#define HEADER_BYTES 20
#define ENTRY_BYTES 20
#define MAX_ENTRIES 16
#define RESTART_DONE BIT(0)
#define RESTART_ACK BIT(1)
#define READY BIT(1)
#define HANDOVER BIT(2)
#define FATAL BIT(0)
#define STOP BIT(3)

static bool __init valid_item(void __iomem *p, size_t size, u32 pids)
{
    return !IS_ERR_OR_NULL(p) && size == HEADER_BYTES + ENTRY_BYTES * MAX_ENTRIES &&
           readl(p) == 0x504d5324 && readl(p + 8) == pids &&
           (readl(p + 4) & 0x1ff) == 0x101 && // SMP2P v1 with SSR acknowledgement
           readw(p + 14) <= MAX_ENTRIES;
}

static int __init dsp_flags(void __iomem *in)
{
    unsigned int n = readw(in + 14), i;
    char name[16];

    if (n > MAX_ENTRIES)
        return -EINVAL;
    for (i = 0; i < n; i++) {
        void __iomem *entry = in + HEADER_BYTES + ENTRY_BYTES * i;

        memcpy_fromio(name, entry, sizeof(name));
        if (!strncmp(name, "slave-kernel", sizeof(name)))
            return readl(entry + sizeof(name)) & 0xf;
    }
    return -ENOENT;
}

static int __init handoff(struct platform_device *pdev)
{
    void __iomem *in, *out;
    size_t ilen = 0, olen = 0;
    int irq, flags, i;
    bool scanned = false;

    if (!pdev->dev.driver || strcmp(pdev->dev.driver->name, "qcom_smp2p") ||
        !platform_get_drvdata(pdev))
        return -ENODEV;
    irq = platform_get_irq(pdev, 0);
    if (irq <= 0)
        return -ENODEV;
    in = (void __iomem *)qcom_smem_get(CDSP_PID, INBOUND, &ilen);
    out = (void __iomem *)qcom_smem_get(CDSP_PID, OUTBOUND, &olen);
    if (!valid_item(in, ilen, CDSP_PID) || !valid_item(out, olen, CDSP_PID << 16))
        return -EPROTO;

    for (i = 0; i < 150; ++i) {
        flags = dsp_flags(in);
        if (flags == (READY | HANDOVER)) {
            pr_info("XPS handoff: CDSP ready and handed over, rescan=%u\n", scanned);
            return 0;
        }
        if (flags >= 0 && (flags & (FATAL | STOP)))
            return -EIO;
        if (!scanned && flags == 0 && (readl(in + 16) & RESTART_DONE) &&
            !(readl(out + 16) & RESTART_ACK)) {
            irq_wake_thread(irq, platform_get_drvdata(pdev));
            scanned = true;
            pr_info("XPS handoff: requested SMP2P rescan of pending CDSP restart\n");
        }
        msleep(20);
    }
    pr_warn("XPS handoff: CDSP still waiting, flags=%d, restart=%u, ack=%u, rescan=%u\n",
            dsp_flags(in), !!(readl(in + 16) & RESTART_DONE),
            !!(readl(out + 16) & RESTART_ACK), scanned);
    return -ETIMEDOUT;
}

static int __init xps_handoff_init(void)
{
    struct device_node *np;
    struct platform_device *pdev;
    u32 pid, ids[2];
    int ret;

    if (!of_machine_is_compatible("dell,xps13-9345") || !qcom_smem_is_available())
        return -ENODEV;
    np = of_find_node_by_path("/soc@0/remoteproc@32300000");
    if (!np)
        return -ENODEV;
    ret = of_property_read_bool(np, "qcom,broken-reset");
    of_node_put(np);
    if (!ret)
        return -ENODEV;
    np = of_find_node_by_path("/smp2p-cdsp");
    if (!np)
        return -ENODEV;
    if (of_property_read_u32(np, "qcom,remote-pid", &pid) || pid != CDSP_PID ||
        of_property_read_u32_array(np, "qcom,smem", ids, 2) ||
        ids[0] != INBOUND || ids[1] != OUTBOUND) {
        of_node_put(np);
        return -ENODEV;
    }
    pdev = of_find_device_by_node(np);
    of_node_put(np);
    if (!pdev)
        return -ENODEV;
    device_lock(&pdev->dev);
    ret = handoff(pdev);
    device_unlock(&pdev->dev);
    put_device(&pdev->dev);
    if (ret)
        pr_warn("XPS handoff: CDSP unavailable (%d), skipping attachment\n", ret);
    return ret;
}
static void __exit xps_handoff_exit(void) {}
module_init(xps_handoff_init);
module_exit(xps_handoff_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("XPS 9345 early CDSP restart acknowledgement via the bound SMP2P driver");
