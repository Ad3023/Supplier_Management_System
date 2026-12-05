import ProductDetails from './ProductDetails.jsx'
import ProductForm from './ProductForm.jsx'

export default function ProductPagePanels({
  formMode,
  editingProduct,
  selectedProduct,
  categories,
  onSave,
  onCancel,
  onEdit,
  onCloseDetails,
}) {
  return (
    <>
      {formMode && (
        <ProductForm
          key={`${formMode}-${editingProduct?.id || 'new'}`}
          mode={formMode}
          product={editingProduct}
          categories={categories}
          onSave={onSave}
          onCancel={onCancel}
        />
      )}
      {selectedProduct && (
        <ProductDetails
          product={selectedProduct}
          onClose={onCloseDetails}
          onEdit={onEdit}
        />
      )}
    </>
  )
}
