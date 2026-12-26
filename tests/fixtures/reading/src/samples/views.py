"""What NumPy does with arrays that share their numbers, that are stretched and that are whole.

Each function is run next to what was read from it (``tests/unit/test_reading_arrays.py``).
"""

import copy
import math

import numpy as np


def view_of_a_slice(a, b):
    x = np.array([a, b, a * b])
    y = x[1:]
    y[0] = 5.0
    return x[1]


def view_after(a, b):
    x = np.array([a, b, a * b])
    y = x[1:]
    x[1] = 7.0
    return y[0]


def list_slice_is_a_copy(a, b):
    x = [a, b, a * b]
    y = x[1:]
    y[0] = 5.0
    return x[1]


def in_place_alias(a, b):
    x = np.array([a, b])
    y = x
    y += 1.0
    return x[0]


def list_in_place(a, b):
    x = [a]
    y = x
    y += [b]
    return x[1]


def not_in_place(a, b):
    x = np.array([a, b])
    y = x
    y = y + 1.0
    return x[0]


def asarray_alias(a, b):
    x = np.array([a, b])
    y = np.asarray(x)
    y[0] = 3.0
    return x[0]


def array_copy(a, b):
    x = np.array([a, b])
    y = np.array(x)
    y[0] = 3.0
    return x[0]


def copy_method(a, b):
    x = np.array([a, b])
    y = x.copy()
    y[0] = 3.0
    return x[0]


def whole_array(a, b):
    x = np.array([0, 0])
    x[0] = a
    return x[0]


def whole_array_in_place(a, b):
    x = np.array([1, 2])
    x = x * a
    x[0] = b
    return x[0]


def whole_like(a, b):
    x = np.zeros_like(np.array([1, 2]))
    x[0] = a
    return x[0]


def whole_list_is_no_array(a, b):
    x = [0, 0]
    x[0] = a
    return x[0]


def full_whole(a, b):
    x = np.ones(2) * 2
    x[0] = a
    return x[0] + x[1]


def range_array(a, b):
    x = np.arange(3)
    x[0] = a
    return x[0]


def inner_of_matrices(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    n = np.array([[3.0, a], [b, 1.0]])
    return np.inner(m, n)[0][1]


def vdot_of_matrices(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    n = np.array([[3.0, a], [b, 1.0]])
    return np.vdot(m, n)


def product_of_a_matrix(a, b):
    return np.prod(np.array([[a, b], [2.0, 3.0]]))


def mean_of_a_matrix(a, b):
    return np.mean(np.array([[a, b], [2.0, 3.0]]))


def sum_of_a_matrix(a, b):
    return np.sum(np.array([[a, b], [2.0, 3.0]]))


def python_sum_of_a_matrix(a, b):
    return sum(np.array([[a, b], [2.0, 3.0]]))[1]


def cross_of_matrices(a, b):
    m = np.array([[a, b, 1.0], [1.0, 2.0, a], [b, 0.0, 1.0]])
    n = np.array([[1.0, 0.0, b], [a, 1.0, 1.0], [0.0, a, b]])
    return np.cross(m, n)[0][1]


def shifted_eye(a, b):
    return np.eye(3, k=1)[0][1] * a


def wide_eye(a, b):
    return len(np.eye(2, M=3)[0]) * a


def outer_of_matrices(a, b):
    m = np.outer(np.array([[a, b], [1.0, 2.0]]), np.array([a, b]))
    return m[2][0]


def max_of_a_matrix(a, b):
    return np.max(np.array([[a, b], [2.0, 3.0]]))


def column(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    return m[:, 1][0]


def column_changed(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    c = m[:, 1]
    c[0] = 9.0
    return m[0][1]


def transposed_changed(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    t = m.T
    t[0][1] = 9.0
    return m[1][0]


def row_changed(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    r = m[0]
    r[0] = 9.0
    return m[0][0]


def rows_copied(a, b):
    r = np.array([a, b])
    m = np.array([r, r])
    r[0] = 9.0
    return m[0][0]


def rows_of_a_list(a, b):
    r = [a, b]
    m = [r, r]
    r[0] = 9.0
    return m[1][0]


def repeated_rows(a, b):
    m = [[0.0] * 2] * 2
    m[0][0] = a
    return m[1][0]


def slice_added_in_place(a, b):
    x = np.array([a, b, 1.0])
    x[1:] += a
    return x[2] * x[1]


def slice_set(a, b):
    x = np.array([a, b, 1.0])
    x[:2] = np.array([b, a])
    return x[0]


def swapped_views(a, b):
    x = np.array([a, b])
    x[0], x[1] = x[1], x[0]
    return x[0]


def swapped_slices(a, b):
    x = np.array([a, b])
    x[:1], x[1:] = x[1:], x[:1]
    return x[0] - 2 * x[1]


def swapped_rows(a, b):
    m = np.array([[a, 1.0], [b, 2.0]])
    m[0], m[1] = m[1], m[0]
    return m[0][0] - 2 * m[1][0]


def overlapping(a, b):
    x = np.array([a, b, 3.0])
    x[1:] = x[:-1]
    return x[2]


def overlapping_in_place(a, b):
    x = np.array([a, b, 3.0])
    x[1:] += x[:-1]
    return x[2]


def argument_changed(a, b):
    x = np.array([a, b])

    def change(y):
        y[0] = 4.0
        return y[1]

    c = change(x)
    return x[0] * c


def power_of_whole(a, b):
    x = np.array([1, 2]) / 2
    x[0] = a
    return x[0]


def reversed_view(a, b):
    x = np.array([a, b])
    y = x[::-1]
    y[0] = 2.0
    return x[1]


def ravel_view(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    r = m.ravel()
    r[0] = 3.0
    return m[0][0]


def flatten_copy(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    r = m.flatten()
    r[0] = 3.0
    return m[0][0]


def reshaped(a, b):
    m = np.array([a, b, 1.0, 2.0]).reshape(2, 2)
    return m[1][0] + m[0][1]


def broadcast_column(a, b):
    m = np.array([[a], [b]]) + np.array([1.0, 2.0])
    return m[1][0]


def matrix_times_vector(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    return (m @ np.array([b, a]))[0]


def vector_times_matrix(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    return (np.array([b, a]) @ m)[0]


def star_is_no_matrix_product(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    return (m * m)[0][1]


def compared(a, b):
    x = np.array([a, b])
    return np.where(x > 0, x, 0.0)[0]


def any_of(a, b):
    if np.any(np.array([a, b]) > 1):
        return a
    return b


def tuple_added(a, b):
    return ((a,) + (b,))[1]


def list_times(a, b):
    return ([a] * 2)[1] * b


def scalar_array(a, b):
    return np.array(a) * b


def norm_of_two(a, b):
    return np.linalg.norm([a, b]) ** 2


def zeros_filled(a, b):
    x = np.zeros((2, 2))
    x[0, 1] = a
    x[1] = b
    return x[0][1] + x[1][0] * 3


def zeros_row(a, b):
    x = np.zeros((2, 2))
    r = x[1]
    r[:] = a
    return x[1, 1] + b


def ones_like(a, b):
    x = np.ones_like(np.array([a, b]))
    x[0] = b
    return x[0] + x[1]


def where_arrays(a, b):
    x = np.array([a, b])
    return np.where(x > 0, x, 0.0).sum()


def where_mixed(a, b):
    x = np.array([a, b])
    return np.where(x > 1.0, x**2, -x)[1]


def any_all(a, b):
    x = np.array([a, b])
    if np.any(x > 1) and not np.all(x > 1):
        return a
    return b


def any_method(a, b):
    return a if (np.array([a, b]) < 0).any() else b


def mask(a, b):
    x = np.array([a, b, 1.0])
    return x[x > 0][0]


def picked(a, b):
    x = np.array([a, b, 1.0])
    y = x[[2, 0]]
    y[0] = 5.0
    return x[2] + y[1]


def concatenated(a, b):
    x = np.concatenate([np.array([a, b]), [1.0, 2.0]])
    x[0] = b
    return x[0] + x[3] * a


def concatenated_rows(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    return np.concatenate((m, m), axis=1)[1][2] + np.concatenate((m, 2 * m))[2][1]


def hstacked(a, b):
    return (
        np.hstack([a, np.array([b, 1.0])])[1]
        + np.hstack((np.ones((2, 1)) * a, np.zeros((2, 2))))[1][0]
    )


def vstacked(a, b):
    m = np.vstack([np.array([a, b]), np.array([[1.0, a], [b, 2.0]])])
    return m[2][0] + m[0][1] * m[1][1]


def columned(a, b):
    m = np.column_stack([np.array([a, b]), np.array([1.0, 2.0])])
    return m[1][0] + m[0][1]


def stacked_last(a, b):
    m = np.stack([np.array([a, b]), np.array([1.0, 2.0])], axis=-1)
    return m[1][0] + m[0][1]


def appended(a, b):
    return np.append(np.array([[a, b]]), 3.0)[1] + len(np.append([a], [b, b]))


def axis_sum(a, b):
    m = np.array([[a, b, 1.0], [2.0, a, b]])
    return m.sum(axis=0)[1] + np.sum(m, axis=1)[1] + np.sum(m, 0)[2]


def axis_last(a, b):
    m = np.array([[a, b, 1.0], [2.0, a, b]])
    return np.sum(m * m, axis=-1)[0] + m.mean(axis=0)[2]


def axis_max(a, b):
    m = np.array([[a, b, 1.0], [2.0, a, b]])
    return np.max(m, axis=0)[1] - m.min(axis=1)[0]


def axis_norm(a, b):
    m = np.array([[a, b, 1.0], [2.0, a, b]])
    return np.linalg.norm(m, axis=1)[1] + np.linalg.norm(m, axis=0)[0]


def norms(a, b):
    x = np.array([a, b, -1.0])
    return np.linalg.norm(x, 1) + np.linalg.norm(x, np.inf) + np.linalg.norm(x, 2)


def norm_of_a_matrix(a, b):
    return np.linalg.norm(np.array([[a, b], [1.0, 2.0]]))


def norm_two_of_a_matrix(a, b):
    return np.linalg.norm(np.array([[a, b], [1.0, 2.0]]), 2)


def new_axis(a, b):
    x = np.array([a, b])
    d = x[:, None] - x[None, :]
    return d[1][0] + 2 * d[0][1]


def distances(a, b):
    p = np.array([[a, b], [1.0, 2.0], [b, a]])
    d = p[:, np.newaxis, :] - p[np.newaxis, :, :]
    return np.sqrt((d**2).sum(axis=-1))[0][1]


def dots(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    return m[..., 0][1] + m[..., 1].sum()


def row_set(a, b):
    m = np.zeros((2, 3))
    m[1, :] = np.array([a, b, 1.0])
    m[:, 2] += 4.0
    return m[1, 2] * a + m[0, 2] + m[1, 1]


def block_set(a, b):
    m = np.zeros((3, 3))
    m[:2, 1:] = np.array([[a, b], [b, a]])
    m[1:, 0] = 7.0
    return m[1, 2] - 2 * m[0, 1] + m[2, 0] * m[1, 0] + m[0, 0]


def loop_changes_rows(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    for row in m:
        row *= 2.0
        row[0] += 1.0
    return m[0][0] * m[1][1]


def loop_number_is_no_view(a, b):
    x = np.array([a, b])
    for y in x:
        y *= 2.0
    return x[0]


def steps(a, b):
    x = np.array([a, b, 1.0, 2.0, 3.0])
    x[::2] = 0.0
    x[1::2] *= 3.0
    return x[1] + x[3] + x[4]


def negative_places(a, b):
    x = np.array([a, b, 1.0])
    x[-1] = a * b
    x[-2:] -= 1.0
    return x[2] + x[1]


def reshaped_grid(a, b):
    x = np.arange(4) * a
    m = x.reshape(2, -1) + b
    return m[1][0] + m.T[1][0]


def grid(a, b):
    x = np.linspace(a, b, 5)
    return x[1] + 2 * x[4] + x[0]


def grid_named(a, b):
    return np.linspace(a, b, num=3)[1]


def diagonal(a, b):
    d = np.diag([a, b])
    return d[0][0] + d[1][0] + np.trace(d @ d) + np.diag(np.array([[a, 1.0], [b, 2.0]]))[1]


def filled_later(a, b):
    x = np.empty(3)
    x[0] = a
    x[1:] = b
    return x[0] - x[2]


def never_filled(a, b):
    x = np.empty(3)
    x[0] = a
    return x[1]


def full_of_whole(a, b):
    x = np.full(2, 1)
    x[0] = a
    return x[0]


def full_like(a, b):
    return np.full_like(np.array([1.0, 2.0]), a)[1]


def full_like_whole(a, b):
    return np.full_like(np.array([1, 2]), a)[1]


def as_type(a, b):
    x = np.array([1, 2]).astype(float)
    x[0] = a
    return x[0] / x[1]


def as_type_whole(a, b):
    return np.array([a, b]).astype(int)[0]


def real_dtype(a, b):
    x = np.zeros(2, dtype=float)
    x[0] = a
    y = np.array([0, 0], dtype=np.float64)
    y[1] = b
    return x[0] + y[1]


def half_dtype(a, b):
    x = np.zeros(2, np.float32)
    x[0] = a
    return x[0]


def rows_swapped(a, b):
    m = np.array([[a, 1.0], [b, 2.0]])
    m[[0, 1]] = m[[1, 0]]
    return m[0][0]


def helper_changes(x, k):
    x[0] = k
    return x


def changed_by_a_function(a, b):
    x = np.array([a, b])
    y = helper_changes(x, 3.0)
    y[1] = 4.0
    return x[0] * x[1]


def changed_part(a, b):
    x = np.array([a, b, 1.0])
    helper_changes(x[1:], 5.0)
    return x[1]


def kept_in_a_list(a, b):
    out = []
    x = np.array([a, b])
    for k in range(3):
        x += 1.0
        out.append(x)
    return out[0][0]


def copied_into_a_list(a, b):
    out = []
    x = np.array([a, b])
    for k in range(3):
        x = x + 1.0
        out.append(x)
    return out[0][0]


def array_of_a_list(a, b):
    out = []
    x = np.array([a, b])
    for k in range(3):
        x = x * 2.0
        out.append(x)
    m = np.array(out)
    x[0] = 0.0
    return m[2][0] + m[0][1]


def shallow_copy(a, b):
    x = [[a, b], [1.0]]
    y = copy.copy(x)
    y[0][0] = 5.0
    y[1] = [2.0]
    return x[0][0] + x[1][0]


def list_copy_method(a, b):
    x = [a, b]
    y = x.copy()
    y[0] = 5.0
    return x[0]


def list_slice_set(a, b):
    x = [a, b, 1.0]
    x[1:] = [2.0]
    return len(x) * a + x[1]


def list_doubled(a, b):
    x = [a, b]
    y = x
    y *= 2
    return x[3]


def in_place_whole(a, b):
    x = np.array([1, 2])
    x += 1
    return x[0] * a


def in_place_whole_fails(a, b):
    x = np.array([1, 2])
    x *= a
    return x[0]


def divided_whole(a, b):
    x = np.array([1, 2]) / 2
    x[0] += a
    return x[0]


def squeezed(a, b):
    x = np.array([[a, b]])
    y = np.squeeze(x)
    y[0] = 2.0
    return x[0][0] + y[1]


def transposed_twice(a, b):
    m = np.array([[a, b, 1.0], [2.0, 3.0, 4.0]])
    m.T[2] = 9.0
    return m[0][2] + m[1][2] + m.T.T[0][1]


def vector_transposed(a, b):
    x = np.array([a, b])
    x.T[0] = 3.0
    return x[0]


def matrix_product(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    n = np.array([[1.0, a], [b, 0.0]])
    return (m @ n)[0][1] + (m.T @ n)[1][0] + m.dot(n)[1][1]


def quadratic(a, b):
    x = np.array([a, b])
    m = np.array([[2.0, 1.0], [1.0, 3.0]])
    return x @ m @ x


def inner_of_vectors(a, b):
    return np.inner([a, b], [b, 2.0])


def outer(a, b):
    m = np.outer([a, b], [1.0, b, a])
    return m[1][2] + m[0][1]


def rotation(a, b):
    c, s = math.cos(a), math.sin(a)
    r = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    return (r @ np.array([b, 1.0, 2.0]))[1] + (r.T @ r)[0][0]


def cross_rows(a, b):
    m = np.array([[a, b, 1.0], [2.0, a, b]])
    return np.cross(m, np.array([0.0, 0.0, 1.0]))[1][0] + np.cross(m[0], m[1])[2]


def flattened(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    r = m.flatten()
    r[0] = 3.0
    return m[0][0] + r[1] + m.ravel()[2]


def to_list(a, b):
    x = np.array([a, b]).tolist()
    y = x
    y.append(1.0)
    return len(x) * a


def tuple_index(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    place = (0, 1)
    return m[place]


def chained_store(a, b):
    x = y = np.zeros(2)
    x[0] = a
    return y[0]


def unpacked_rows(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    p, q = m
    p[0] = 5.0
    return m[0][0] + q[1]


def starred(a, b):
    x = np.array([a, b, 1.0])
    first, *rest = x
    x[1] = 9.0
    return rest[0] + first


def plus_is_a_copy(a, b):
    x = np.array([a, b])
    y = +x
    y[0] = 1.0
    return x[0]


def python_any(a, b):
    return a if any([[], [0]]) else b


def pure_max(a, b):
    return np.max(np.array([a, b, 1.0])) + max(np.array([a, b]))


def np_max_axis_zero(a, b):
    return np.max(np.array([a, b, 1.0]), 0)


def empty_sum(a, b):
    return np.sum(np.array([a, b])[2:]) + a


def scalar_functions(a, b):
    return np.sum(a) + np.mean([a, b]) + np.square(a) + np.abs(b)


def elementwise_functions(a, b):
    x = np.array([[a, b], [1.0, 2.0]])
    return np.sum(np.maximum(x, np.array([0.5, 1.5]))) + np.hypot(x[0], 2.0)[1]


def clipped(a, b):
    return np.clip(np.array([a, b]), -1.0, 1.0).sum()


def signs(a, b):
    return np.sign(np.array([a, b])) @ np.array([a, b])


def powers(a, b):
    x = np.array([a, b])
    return (x ** np.array([1, 2])).sum() + (2.0 ** np.array([1, 3]))[1]


def tensor(a, b):
    t = np.zeros((2, 2, 2))
    t[1, 0, 1] = a
    t[:, 1, :] = b
    return t[1][0][1] + t.sum() + t.T[1][0][1]


def broadcast_fails(a, b):
    return (np.array([a, b]) + np.array([1.0, 2.0, 3.0]))[0]


def product_axis(a, b):
    m = np.array([[a, b], [2.0, 3.0]])
    return np.prod(m, axis=0)[1] + m.prod()


def nested_views(a, b):
    m = np.arange(6).reshape(2, 3) * a
    v = m[:, 1:]
    w = v[1]
    w[0] = b
    v[0, :] = 1.0
    return m[1][1] + m[0][2] + m[0][0]


def reversed_rows(a, b):
    m = np.array([[a, b], [1.0, 2.0]])
    n = m[::-1, ::-1]
    n[0, 0] = 8.0
    return m[1][1] + n[1][1]


def mask_set(a, b):
    x = np.array([a, b, 1.0])
    x[x > 0.5] = 0.25
    return x[0] + 2 * x[1] + x[2]


def mask_added(a, b):
    x = np.array([a, b, 1.0])
    x[x < 0] += 10.0
    return x[0] + 2 * x[1]


def picked_set(a, b):
    x = np.array([a, b, 1.0])
    x[[0, 2]] = np.array([b, a])
    return x[0] + 2 * x[2]


def empty_like(a, b):
    x = np.empty_like(np.array([a, b]))
    x[:] = 1.5
    return x[1] * a


def stacked(a, b):
    m = np.stack([np.array([a, b]), np.array([b, 2 * a])], axis=1)
    return m[0][1]


def stacked_apart(a, b):
    m = np.stack([np.array([a, b]), np.array([3 * b, 2 * a])], axis=1)
    return m[0][1]


def whole_numbers(x):
    out = np.zeros(2, dtype=int)
    out[0] = x
    return out[0]


def rounded(x):
    return np.array([x, 1.0], dtype=int)[0]


def anys(a):
    m = np.array([[1.0, 0.0], [1.0, 1.0]])
    if np.all(m, axis=1)[0]:
        return a
    return -a


def added(a, b):
    return np.array([a, b], ndmin=2)[0][1]


def half(x):
    return np.array([x], dtype=np.float32)[0]


def sum_of_something(x):
    return np.sum(x**2)


def dot_of_something(x, y):
    return np.dot(2 * x, y)


def at_of_something(x, y):
    return x @ y


def norm_of_something(x, y):
    return np.linalg.norm(x - y)
