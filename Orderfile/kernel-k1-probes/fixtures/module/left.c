/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/init.h>
#include <linux/module.h>
#include "workload.h"

static unsigned int seed = 7;
module_param(seed, uint, 0400);

static noinline unsigned int k1_local(unsigned int value)
{
	return 3 * value + 1;
}

noinline unsigned int k1_left(unsigned int value)
{
	return k1_local(value);
}

static int __init k1_start(void)
{
	unsigned int left = k1_left(seed);
	unsigned int right = k1_right(seed);

	if (left != 3 * seed + 1 || right != seed + 5)
		return -EINVAL;
	pr_info("orderfile_k1 oracle seed=%u left=%u right=%u\n", seed, left, right);
	return 0;
}

static void __exit k1_stop(void)
{
	pr_info("orderfile_k1 unload\n");
}

module_init(k1_start);
module_exit(k1_stop);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Orderfile K1 research fixture");
