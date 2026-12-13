use pyo3::prelude::*;
// A Rust panic must not reach pyo3 as PanicException (a BaseException that
// `except Exception` misses): `guarded` turns it into the coded JSON error.
#[pyfunction]
fn request(py: Python<'_>, root: String, body: String) -> String {
    py.detach(move || ykn_service::guarded(|| ykn_service::request(&root, &body)))
}
#[pyfunction]
fn put(py: Python<'_>, root: String, data: Vec<u8>) -> String {
    py.detach(move || ykn_service::guarded(|| ykn_service::put(&root, &data)))
}
/// Test hook, built only with `--features panic-test`: panics on purpose.
#[cfg(feature = "panic-test")]
#[pyfunction]
fn _panic_for_test(py: Python<'_>) -> String {
    py.detach(|| ykn_service::guarded(|| panic!("deliberate panic for the boundary test")))
}
#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(request, m)?)?;
    #[cfg(feature = "panic-test")]
    m.add_function(wrap_pyfunction!(_panic_for_test, m)?)?;
    m.add_function(wrap_pyfunction!(put, m)?)
}
