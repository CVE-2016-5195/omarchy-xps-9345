// SPDX-License-Identifier: GPL-2.0-only
/* Match the Dell hardware-test device tree before using the X1E QMP addresses. */
static int xps_cells(const void *fdt, int node, const char *prop,
                     const unsigned int *expected, int count)
{
    int len;
    const fdt32_t *p = fdt_getprop(fdt, node, prop, &len);
    if (!p || len != count * (int)sizeof(*p))
        return 0;
    for (int i = 0; i < count; ++i)
        if (fdt32_to_cpu(p[i]) != expected[i])
            return 0;
    return 1;
}

static int xps_cdsp_machine(const void *fdt, int node)
{
    int a = fdt_path_offset(fdt, "/soc@0/power-management@c300000");
    int i = fdt_path_offset(fdt, "/soc@0/mailbox@408000");
    if (node < 0 || a < 0 || i < 0 ||
        node != fdt_path_offset(fdt, "/soc@0/remoteproc@32300000") ||
        fdt_node_check_compatible(fdt, 0, "dell,xps13-9345") ||
        fdt_node_check_compatible(fdt, 0, "qcom,x1e80100") ||
        fdt_node_check_compatible(fdt, node, "qcom,x1e80100-cdsp-pas") ||
        !fdt_getprop(fdt, node, "qcom,broken-reset", NULL) ||
        fdt_node_check_compatible(fdt, a, "qcom,x1e80100-aoss-qmp") ||
        fdt_node_check_compatible(fdt, i, "qcom,x1e80100-ipcc"))
        return 0;
    const unsigned int aoss[] = {0, 0x0c300000, 0, 0x400};
    const unsigned int ipcc[] = {0, 0x00408000, 0, 0x1000};
    const unsigned int qmp[] = {fdt_get_phandle(fdt, a)};
    const unsigned int mbox[] = {fdt_get_phandle(fdt, i), 0, 0};
    return qmp[0] && mbox[0] &&
        xps_cells(fdt, a, "reg", aoss, 4) &&
        xps_cells(fdt, i, "reg", ipcc, 4) &&
        xps_cells(fdt, a, "mboxes", mbox, 3) &&
        xps_cells(fdt, node, "qcom,qmp", qmp, 1);
}
