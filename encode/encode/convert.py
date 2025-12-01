import fitz  # PyMuPDF
import os
import sys
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stderr)  # 确保错误信息输出到stderr
    ]
)
logger = logging.getLogger('PDFConverter')

# 将PDF文件转换为高质量PNG图片
def convert_pdf_to_png(pdf_path, output_dir):
    try:
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}")
    
        if not os.access(pdf_path, os.R_OK):
            raise PermissionError(f"无法读取PDF文件: {pdf_path}")
        
        logger.info(f"开始转换PDF: {pdf_path} -> {output_dir}")
        
        os.makedirs(output_dir, exist_ok=True)
        logger.info(f"创建输出目录: {output_dir}")
        
        try:
            pdf_document = fitz.open(pdf_path)
            page_count = len(pdf_document)
            logger.info(f"PDF文档页数: {page_count}")
        except Exception as e:
            raise ValueError(f"无法打开PDF文件，可能已损坏或格式不支持: {str(e)}")
        
        if page_count == 0:
            raise ValueError("PDF文档为空，没有可转换的页面")
        
        png_paths = []
        clean_name = pdf_path.replace("uploads/", "").replace(".pdf", "")
        

        zoom = 300 / 72
        mat = fitz.Matrix(zoom, zoom)

        page = pdf_document.load_page(0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        output_filename = f"{clean_name}.png"
        output_path = os.path.join(output_dir, output_filename)
        pix.save(output_path)
        png_paths.append(output_path)
 
        pdf_document.close()
        
        if png_paths:
            # absolute_path = os.path.abspath(png_paths[0])
            logger.info(f"转换完成，返回路径: {png_paths[0]}")
            
            # 刷新输出缓冲区
            print(png_paths[0])
            sys.stdout.flush()  # 强制刷新缓冲区
            
            return png_paths[0]
        else:
            raise ValueError("成功转换了0个页面，未生成任何PNG图片")
        
    except Exception as e:
        logger.error(f"PDF转换失败: {str(e)}")
        # 将错误信息输出到标准错误，并立即刷新
        sys.stderr.write(f"ERROR: {str(e)}\n")
        sys.stderr.flush()
        sys.exit(1)  # 非零退出码表示错误

if __name__ == "__main__":
    if len(sys.argv) != 3:
        error_msg = "用法: python pdf_converter.py <pdf_path> <output_dir>"
        print(error_msg, file=sys.stderr)
        sys.exit(1)
    
    pdf_path = sys.argv[1]
    output_dir = sys.argv[2]
    
    convert_pdf_to_png(pdf_path, output_dir)