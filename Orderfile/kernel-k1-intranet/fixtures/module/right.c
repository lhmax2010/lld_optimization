/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/compiler.h>
#include "workload.h"

static noinline unsigned int k1_local(unsigned int value)
{
	return value + 5;
}

noinline unsigned int k1_right(unsigned int value)
{
	return k1_local(value);
}
