from functools import wraps
import os 
from typing import Callable, Any, Union, Optional

def check_extension(path: str, extension: str) -> bool:
    _, ext = os.path.splitext(path)
    return ext.lower() == extension.lower()

def in_dbg_mode() -> bool:
    return str(os.getenv("DEBUG", "0")).lower() in ("1", "true", "yes", "on")

def debug_only(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        debug_flag = in_dbg_mode()
        if debug_flag:
            return func(*args, **kwargs)
        else:
            return None
    return wrapper

@debug_only
def dbg_requires(
    condition_or_func: Union[bool, Callable[[Any], bool]], 
    arguments: Optional[Any] = None, 
    message: str = "Precondition failed"
) -> None:
    if callable(condition_or_func):
        # condition_or_func is a function, arguments must be provided
        if not condition_or_func(arguments):
            raise AssertionError(message)
    else:
        # condition_or_func is a boolean
        if not condition_or_func:
            raise AssertionError(arguments if arguments is not None else message)
  
@debug_only
def dbg_loop_invariant(
    condition_or_func: Union[bool, Callable[[Any], bool]], 
    arguments: Optional[Any] = None, 
    message: str = "Loop Invariant failed"
) -> None:
    if callable(condition_or_func):
        # condition_or_func is a function, arguments must be provided
        if not condition_or_func(arguments):
            raise AssertionError(message)
    else:
        # condition_or_func is a boolean
        if not condition_or_func:
            raise AssertionError(arguments if arguments is not None else message)

@debug_only
def dbg_ensures(
    condition_or_func: Union[bool, Callable[[Any], bool]], 
    arguments: Optional[Any] = None, 
    message: str = "Postcondition failed"
) -> None:
    if callable(condition_or_func):
        # condition_or_func is a function, arguments must be provided
        if not condition_or_func(arguments):
            raise AssertionError(message)
    else:
        # condition_or_func is a boolean
        if not condition_or_func:
            raise AssertionError(arguments if arguments is not None else message)

@debug_only      
def dbg_assert(
    condition_or_func: Union[bool, Callable[[Any], bool]], 
    arguments: Optional[Any] = None, 
    message: str = "Assertion failed"
) -> None:
    if callable(condition_or_func):
        # condition_or_func is a function, arguments must be provided
        if not condition_or_func(arguments):
            raise AssertionError(message)
    else:
        # condition_or_func is a boolean
        if not condition_or_func:
            raise AssertionError(arguments if arguments is not None else message)

@debug_only
def dbg_print(content) -> None:
    print(content)