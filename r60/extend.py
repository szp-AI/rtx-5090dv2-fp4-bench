"""Compile extra power-of-two shapes and compare register allocation only."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from four60 import test
def variants():
    shapes=[]
    for w in [4,8,16]:
        for un in [8,16,32,64,128]:
            for order in ('0132','0213','0123','0321'):
                for compiler in ('-O3','-O1'):
                    if w==4 and un==32:continue
                    shapes.append([w,48//w,un,'paired',order,compiler])
    return shapes
if __name__=='__main__':test(variants())
