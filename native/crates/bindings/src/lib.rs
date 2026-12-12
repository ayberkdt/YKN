use pyo3::prelude::*;
#[pyfunction]
fn request(py: Python<'_>, root: String, body: String) -> String {
    py.detach(move || ykn_service::request(&root, &body))
}
#[pyfunction]
fn put(py: Python<'_>, root: String, data: Vec<u8>) -> String {
    py.detach(move || ykn_service::put(&root, &data))
}
#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(request, m)?)?;
    m.add_function(wrap_pyfunction!(put, m)?)
}
