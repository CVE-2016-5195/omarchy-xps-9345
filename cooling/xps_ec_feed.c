// SPDX-License-Identifier: GPL-2.0-only
/*
 * Thermal-only backport for the original Omarchy 9345 device tree.
 * Protocol and channel order from Aleksandrs Vinarskis' 7 Dec 2026 v9
 * patches 2/3 and 3/3, copyright (c) 2026 Aleksandrs Vinarskis.
 * No IRQ, direct fan control, sleep commands, reset or flash operations.
 * Register only an overlay-created client on the checked controller.
 */
#include <linux/module.h>
#include <linux/i2c.h>
#include <linux/iio/consumer.h>
#include <linux/of.h>
#include <linux/unaligned.h>
#include <linux/workqueue.h>
#include "feed.inc"

#define BUS "/soc@0/geniqup@bc0000/i2c@b94000"
#define SPI "/soc@0/geniqup@bc0000/spi@b94000"
#define N 7
static const u8 profile[] = {
    0xff, 0x54, 1, 0x00, 0x2b, 2, 0x44, 0x2a, 3, 0x44, 0x2b, 4, 0x44, 0x28,
    5, 0x55, 0x2a, 6, 0x44, 0x26, 7, 0x44, 0x2b
};
static int overlay_id;
static bool report;
module_param(report, bool, 0600);
MODULE_PARM_DESC(report, "Send Dell thermal reports (default off for sensor validation)");
static unsigned long samples, reports, errors;
module_param(samples, ulong, 0444);
module_param(reports, ulong, 0444);
module_param(errors, ulong, 0444);

struct feed {
    struct i2c_client *client;
    struct iio_channel *channel[N];
    struct delayed_work poll;
    int values[N];
    bool initialized;
};

static ssize_t temperatures_show(struct device *dev, struct device_attribute *attr, char *buf)
{
    struct feed *f = dev_get_drvdata(dev);
    int i, off = 0;

    for (i = 0; i < N; i++)
        off += sysfs_emit_at(buf, off, "%d%c", READ_ONCE(f->values[i]),
                             i == N-1 ? '\n' : ' ');
    return off;
}
static DEVICE_ATTR_RO(temperatures);
static struct attribute *feed_attrs[] = { &dev_attr_temperatures.attr, NULL };
ATTRIBUTE_GROUPS(feed);

static int send(struct feed *f, const u8 *buf, int n)
{
    int ret = i2c_master_send(f->client, buf, n);
    return ret == n ? 0 : (ret < 0 ? ret : -EIO);
}

static void poll_ec(struct work_struct *work)
{
    struct feed *f = container_of(to_delayed_work(work), struct feed, poll);
    int t[N], i, ret;
    u8 msg[] = { 0xfb, 0x20, 0, 0x02, 0, 0 };

    for (i = 0; i < N; i++) {
        ret = iio_read_channel_processed(f->channel[i], &t[i]);
        if (ret < 0)
            goto fail;
        if (t[i] <= 0 || t[i] > 125000) {
            ret = -ERANGE;
            goto fail;
        }
    }
    for (i = 0; i < N; i++)
        WRITE_ONCE(f->values[i], t[i]);
    WRITE_ONCE(samples, samples + 1);
    if (!READ_ONCE(report)) {
        f->initialized = false;
        goto again;
    }
    if (!f->initialized) {
        ret = send(f, profile, sizeof(profile));
        if (ret)
            goto fail;
        f->initialized = true;
    }
    for (i = 0; i < N; i++) {
        msg[2] = i + 2;
        put_unaligned_le16(t[i] / 100, msg + 4);
        ret = send(f, msg, sizeof(msg));
        if (ret)
            goto fail;
    }
    WRITE_ONCE(reports, reports + 1);
again:
    queue_delayed_work(system_freezable_wq, &f->poll, msecs_to_jiffies(100));
    return;
fail:
    WRITE_ONCE(errors, errors + 1);
    dev_warn_ratelimited(&f->client->dev, "Thermal feed failed (%d)\n", ret);
    queue_delayed_work(system_freezable_wq, &f->poll, msecs_to_jiffies(1000));
}

static int feed_probe(struct i2c_client *cl)
{
    struct device *dev = &cl->dev;
    struct feed *f;
    int i;
    char name[16];

    struct device_node *parent = of_find_node_by_path(BUS);
    bool matches = parent && dev->of_node && dev->of_node->parent == parent;

    of_node_put(parent);
    if (!matches || cl->addr != 0x3b ||
        !i2c_check_functionality(cl->adapter, I2C_FUNC_I2C))
        return -ENODEV;
    f = devm_kzalloc(dev, sizeof(*f), GFP_KERNEL);
    if (!f)
        return -ENOMEM;
    f->client = cl;
    i2c_set_clientdata(cl, f);
    for (i = 0; i < N; i++) {
        snprintf(name, sizeof(name), "sys_therm%d", i + 1);
        f->channel[i] = devm_iio_channel_get(dev, name);
        if (IS_ERR(f->channel[i]))
            return dev_err_probe(dev, PTR_ERR(f->channel[i]), "missing %s\n", name);
    }
    INIT_DELAYED_WORK(&f->poll, poll_ec);
    queue_delayed_work(system_freezable_wq, &f->poll, msecs_to_jiffies(100));
    return 0;
}

static void feed_stop(struct i2c_client *cl)
{
    struct feed *f = i2c_get_clientdata(cl);
    cancel_delayed_work_sync(&f->poll);
}

static int feed_suspend(struct device *dev)
{
    feed_stop(to_i2c_client(dev));
    return 0;
}

static int feed_resume(struct device *dev)
{
    struct feed *f = dev_get_drvdata(dev);
    f->initialized = false;
    queue_delayed_work(system_freezable_wq, &f->poll, msecs_to_jiffies(100));
    return 0;
}
static DEFINE_SIMPLE_DEV_PM_OPS(feed_pm, feed_suspend, feed_resume);
static const struct of_device_id feed_match[] = {
    { .compatible = "xps9345,thermal-feed" }, {}
};
static struct i2c_driver feed_driver = {
    .driver = {
        .name = "xps-ec-feed",
        .of_match_table = feed_match,
        .dev_groups = feed_groups,
        .pm = pm_sleep_ptr(&feed_pm),
    },
    .probe = feed_probe,
    .remove = feed_stop,
    .shutdown = feed_stop,
};

static int __init feed_init(void)
{
    struct device_node *bus, *spi;
    u32 hz;
    int err;
    bool ok;

    if (!of_machine_is_compatible("dell,xps13-9345"))
        return -ENODEV;
    bus = of_find_node_by_path(BUS);
    spi = of_find_node_by_path(SPI);
    ok = bus && spi && !of_device_is_available(bus) && !of_device_is_available(spi) &&
         !of_get_child_count(bus) && of_device_is_compatible(bus, "qcom,geni-i2c") &&
         !of_property_read_u32(bus, "clock-frequency", &hz) && hz == 100000;
    of_node_put(bus);
    of_node_put(spi);
    if (!ok)
        return -ENODEV;
    err = i2c_add_driver(&feed_driver);
    if (err)
        return err;
    err = of_overlay_fdt_apply(feed_dtbo, sizeof(feed_dtbo), &overlay_id, NULL);
    if (err) {
        i2c_del_driver(&feed_driver);
        if (overlay_id)
            of_overlay_remove(&overlay_id);
    }
    return err;
}
static void __exit feed_exit(void)
{
    i2c_del_driver(&feed_driver);
    if (of_overlay_remove(&overlay_id))
        pr_err("xps_ec_feed: overlay removal failed\n");
}
module_init(feed_init);
module_exit(feed_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Dell XPS 13 9345 thermal feed, local 7.3 backport");
MODULE_IMPORT_NS("IIO_CONSUMER");
