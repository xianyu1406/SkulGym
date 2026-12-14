"""Match CUDA scalar millimetre conversion inside an offline CPU replay only."""

from contextlib import nullcontext
import torch
from torch.overrides import TorchFunctionMode


class CudaScalarDivision(TorchFunctionMode):
    """CUDA applies the float32 reciprocal for a scalar denominator.
    A direct CPU divide rounds 1633/1000 differently at the 1.7 reach edge.
    No indexing by trial or numerical epsilon in decision thresholds.
    """

    def __torch_function__(self, func, types, args=(), kwargs=None):
        if (
            func in (torch.Tensor.div, torch.Tensor.__truediv__, torch.div, torch.true_divide)
            and len(args) == 2
            and isinstance(args[1], (float, int))
            and args[1] != 0
            and not kwargs
            and args[0].dtype in (torch.int32, torch.int64, torch.float32)
        ):
            return args[0].to(dtype=torch.float32) * float(1 / args[1])
        if (
            func in (torch.Tensor.sum, torch.sum)
            and args[0].dtype == torch.float32
            and args[0].ndim == 3
            and args[0].shape[1:] == (4, 4)
            and args[1:] == (2,)
            and not kwargs
        ):
            # Four-neighbour exposure: CUDA uses a binary reduction tree.
            a, b, c, d = args[0].unbind(2)
            return (a + c) + (b + d)
        return func(*args, **(kwargs or {}))


def sim_units(device):
    return CudaScalarDivision() if device == "cpu" else nullcontext()
